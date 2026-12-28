from secrets import token_urlsafe

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api_database import get_session
from backend.auth import COOKIE
from backend.main import create_app
from backend.models import AuthSession, User
from backend.passwords import hash_password
from backend.tests.test_api_database import api_access as api_access
from backend.tests.test_schema import migrated as migrated


pytestmark = pytest.mark.anyio
ORIGIN = "https://test.local"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def application(api_access):
    conn, role, _ = api_access
    password = token_urlsafe(24)
    for name in ("admin", "viewer", "inactive"):
        conn.execute(User.__table__.insert().values(
            username=name, role="admin" if name == "admin" else "viewer",
            password_hash=hash_password(password), is_active=name != "inactive"
        ))
    conn.exec_driver_sql(f"SET LOCAL ROLE {role}")

    def database():
        # Os commits da API ficam dentro da transação do teste.
        with Session(conn, join_transaction_mode="create_savepoint") as db:
            yield db

    app = create_app("test")
    app.dependency_overrides[get_session] = database
    return app, password


def browser(app, origin=ORIGIN):
    return AsyncClient(transport=ASGITransport(app=app), base_url=origin, headers={"Origin": origin})


@pytest.mark.parametrize("name", ["admin", "viewer"])
async def test_login_and_logout(application, name):
    app, password = application
    async with browser(app) as client:
        assert (await client.get("/auth/me")).status_code == 401
        reply = await client.post("/auth/login", json={"username": name, "password": password})
        assert reply.status_code == 200
        profile = reply.json()
        assert set(profile) == {"id", "username", "role"}
        assert profile["username"] == profile["role"] == name
        cookie = reply.headers["set-cookie"].lower()
        assert all(k in cookie for k in ("httponly", "secure", "samesite=strict", "path=/"))
        token = client.cookies[COOKIE]
        assert token not in reply.text and password not in reply.text
        me = await client.get("/auth/me")
        assert me.json() == profile and me.headers["cache-control"] == "no-store"
        out = await client.post("/auth/logout")
        assert out.status_code == 204 and not out.content
        assert COOKIE not in client.cookies
        client.cookies.set(COOKIE, token)
        assert (await client.get("/auth/me")).status_code == 401


async def test_same_failure_for_unknown_inactive_and_wrong_password(application):
    app, password = application
    async with browser(app) as client:
        for name, value in (("missing", password), ("inactive", password), ("admin", "wrong")):
            reply = await client.post("/auth/login", json={"username": name, "password": value})
            assert reply.status_code == 401
            assert reply.json() == {"code": "unauthorized", "detail": "Usuário ou senha inválidos."}
            assert COOKIE not in client.cookies


async def test_validation_does_not_echo_body(application):
    app, password = application
    async with browser(app) as client:
        for data in ({"password": password}, {"username": "bad\x00name", "password": password},
                     {"username": "admin", "password": password, "role": "admin"}):
            reply = await client.post("/auth/login", json=data)
            assert reply.status_code == 422 and password not in reply.text


async def test_origin_checks(application):
    app, password = application
    async with browser(app) as client:
        data = {"username": "admin", "password": password}
        for origin in (None, "null", ORIGIN + ".invalid", ORIGIN + ":8080"):
            client.headers.pop("origin", None)
            if origin:
                client.headers["origin"] = origin
            assert (await client.post("/auth/login", json=data)).status_code == 403
        client.headers["origin"] = ORIGIN
        assert (await client.post("/auth/login", json=data)).status_code == 200
        client.headers["origin"] = "https://other.invalid"
        assert (await client.post("/auth/logout")).status_code == 403
        assert (await client.get("/auth/me")).status_code == 200


async def test_second_login_replaces_session(application, api_access):
    app, password = application
    conn, _, _ = api_access
    async with browser(app) as client:
        data = {"username": "viewer", "password": password}
        assert (await client.post("/auth/login", json=data)).status_code == 200
        old = client.cookies[COOKIE]
        assert (await client.post("/auth/login", json=data)).status_code == 200
        assert old != client.cookies[COOKIE]
        assert len(conn.execute(select(AuthSession.id)).all()) == 1
        async with browser(app) as previous:
            previous.cookies.set(COOKIE, old)
            assert (await previous.get("/auth/me")).status_code == 401


async def test_local_swagger_flow(application):
    app, password = application
    async with browser(app, "http://127.0.0.1:8000") as client:
        paths = (await client.get("/openapi.json")).json()["paths"]
        assert {"/auth/login", "/auth/me", "/auth/logout"} <= set(paths)
        reply = await client.post("/auth/login", json={"username": "viewer", "password": password})
        assert reply.status_code == 200
        assert "secure" not in reply.headers["set-cookie"].lower()
        assert (await client.get("/auth/me")).status_code == 200


async def test_http_outside_loopback(application):
    app, password = application
    async with browser(app, "http://test.local") as client:
        reply = await client.post("/auth/login", json={"username": "viewer", "password": password})
        assert reply.status_code == 403
