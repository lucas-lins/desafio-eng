import logging
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from backend.http_config import logger
from backend.main import create_app
from backend.tests.test_auth import (
    anyio_backend as anyio_backend, api_access as api_access,
    application as application, browser, migrated as migrated,
)


pytestmark = pytest.mark.anyio


@pytest.fixture
def app():
    return create_app("test")


@pytest.fixture
def messages(caplog):
    caplog.set_level(logging.INFO, logger=logger.name)
    return lambda: [r.getMessage() for r in caplog.records if r.name == logger.name]


async def test_request_ids_and_route_template(application, messages):
    app, _ = application
    async with browser(app) as client:
        response = await client.get("/demandas/87654321?token=query_secret", headers={
            "Authorization": "Bearer header_secret", "Cookie": "example=cookie_secret",
            "X-Request-ID": "user_supplied",
        })
        health = await client.get("/health")
    assert response.status_code == 401 and health.status_code == 200
    first = response.headers["x-request-id"]
    assert UUID(first).version == 4 and first != health.headers["x-request-id"]
    log = messages()
    assert len(log) == 2 and first in log[0]
    assert "method=GET route=/demandas/{id} status=401" in log[0]
    assert "duration_ms=" in log[0] and "route=/health status=200" in log[1]
    for marker in ("87654321", "query_secret", "cookie_secret", "header_secret", "user_supplied"):
        assert marker not in log[0]


async def test_body_and_unknown_path_are_private(application, messages):
    app, _ = application
    async with browser(app) as client:
        invalid = await client.post("/auth/login", json={"password": "secret_example"})
        unknown = await client.get("/unknown/secret_example")
    assert invalid.status_code == 422 and invalid.json()["code"] == "validation_error"
    assert unknown.status_code == 404 and unknown.json()["code"] == "not_found"
    assert "secret_example" not in invalid.text + unknown.text + str(messages())


async def test_method_not_allowed_preserves_allow_header(app):
    async with browser(app) as client:
        response = await client.post("/health")
    assert response.status_code == 405 and "GET" in response.headers["allow"]
    assert response.json()["code"] == "method_not_allowed"


@pytest.mark.parametrize("status,code", [
    (401, "unauthorized"), (403, "forbidden"), (409, "conflict"),
    (500, "internal_error"), (503, "service_unavailable"),
])
async def test_error_contract(app, messages, status, code):
    @app.get("/failure")
    def failure():
        if status == 500:
            raise RuntimeError("secret_example")
        if status == 503:
            raise SQLAlchemyError("secret_example")
        raise HTTPException(status, "Operação recusada.")

    async with browser(app) as client:
        result = await client.get("/failure")
    assert result.status_code == status
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["x-request-id"] in messages()[0]
    data = result.json()
    assert set(data) == {"code", "detail"} and data["code"] == code and data["detail"]
    assert "secret_example" not in result.text + str(messages())
