import pytest
from sqlalchemy import text

from backend.access import protected_router
from backend.auth import COOKIE
from backend.main import create_app
from backend.tests.test_api_database import api_access as api_access
from backend.tests.test_auth import anyio_backend as anyio_backend, application as application, browser
from backend.tests.test_schema import migrated as migrated


pytestmark = pytest.mark.anyio
PATH = "/_teste/recurso"
WRITES = ("POST", "PUT", "PATCH", "DELETE")


@pytest.fixture
def protected(application):
    app, password = application
    calls = []
    router = protected_router("/_teste", "Teste")

    @router.api_route("/recurso", methods=["GET", "HEAD", *WRITES])
    def resource():
        calls.append(1)
        return {"ok": True}

    app.include_router(router)
    return app, password, calls


async def login(client, name, password):
    result = await client.post("/auth/login", json={"username": name, "password": password})
    assert result.status_code == 200


async def test_anonymous_access(protected):
    app, _, calls = protected
    async with browser(app) as client:
        for method in ("GET", "HEAD", *WRITES):
            assert (await client.request(method, PATH)).status_code == 401
        assert (await client.get("/health")).status_code == 200
    assert calls == []


@pytest.mark.parametrize("name", ["viewer", "admin"])
async def test_role_permissions(protected, name):
    app, password, calls = protected
    async with browser(app) as client:
        await login(client, name, password)
        for method in ("GET", "HEAD"):
            assert (await client.request(method, PATH)).status_code == 200
        for method in WRITES:
            result = await client.request(method, PATH, headers={"X-Role": "admin"},
                                          json={"role": "admin"})
            assert result.status_code == (200 if name == "admin" else 403)
    assert len(calls) == (2 + len(WRITES) if name == "admin" else 2)


async def test_admin_write_requires_trusted_origin(protected):
    app, password, calls = protected
    async with browser(app) as client:
        await login(client, "admin", password)
        client.headers.pop("origin")
        for method in WRITES:
            assert (await client.request(method, PATH)).status_code == 403
            reply = await client.request(method, PATH, headers={"Origin": "https://other.invalid"})
            assert reply.status_code == 403
    assert calls == []


async def test_invalid_cookie_and_logout(protected):
    app, password, calls = protected
    async with browser(app) as client:
        await login(client, "admin", password)
        old = client.cookies[COOKIE]
        assert (await client.post("/auth/logout")).status_code == 204
        for value in ("invalid", old):
            client.cookies.set(COOKIE, value)
            assert (await client.get(PATH)).status_code == 401
            assert (await client.delete(PATH)).status_code == 401
    assert calls == []


def administrative_change(api_access, sql):
    conn, role, schema = api_access
    assert schema.startswith("test_")
    conn.exec_driver_sql("SET LOCAL ROLE NONE")
    assert conn.execute(text(sql)).rowcount == 1
    conn.exec_driver_sql(f"SET LOCAL ROLE {role}")


async def test_role_change_and_deactivation(protected, api_access):
    app, password, calls = protected
    async with browser(app) as client:
        await login(client, "admin", password)
        assert (await client.patch(PATH)).status_code == 200
        administrative_change(api_access, "UPDATE users SET role='viewer' WHERE username='admin'")
        assert (await client.patch(PATH)).status_code == 403
        assert (await client.get(PATH)).status_code == 200
        administrative_change(api_access, "UPDATE users SET is_active=false WHERE username='admin'")
        assert (await client.get(PATH)).status_code == 401
        assert (await client.post(PATH)).status_code == 401
    assert len(calls) == 2


async def test_expired_session(protected, api_access):
    app, password, calls = protected
    async with browser(app) as client:
        await login(client, "admin", password)
        administrative_change(api_access, """
            UPDATE sessions SET created_at=now() - interval '2 hours',
                                expires_at=now() - interval '1 hour'
        """)
        assert (await client.get(PATH)).status_code == 401
        assert (await client.delete(PATH)).status_code == 401
    assert calls == []


async def test_probe_not_exposed():
    async with browser(create_app("test")) as client:
        assert (await client.get(PATH)).status_code == 404
