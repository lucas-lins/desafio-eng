import asyncio
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend import main
from backend.api_database import api_settings, get_session
from backend.db_config import Settings
from backend.provision_api import configure, check_access
from backend.tests.test_schema import migrated as migrated


@pytest.mark.parametrize("target,role", [("test", "desafio_api_test"), ("dev", "desafio_api")])
def test_separate_accounts(target, role):
    values = dict(POSTGRES_DB="dev", POSTGRES_TEST_DB="test",
                  API_PASSWORD="fake-dev", API_TEST_PASSWORD="fake-test")
    cfg = api_settings(target, values)
    assert cfg.username == role and cfg.database == target
    assert cfg.password not in repr(cfg)


@pytest.mark.parametrize("other", ["APP_PASSWORD", "POSTGRES_TEST_PASSWORD", "API_PASSWORD"])
def test_no_reused_password(other):
    with pytest.raises(ValueError, match="Separe"):
        api_settings("test", {"API_TEST_PASSWORD": "fake", other: "fake"})


def test_missing_password():
    with pytest.raises(ValueError, match="API_TEST_PASSWORD"):
        api_settings("test", {})


def test_request_session(monkeypatch):
    # Rota exclusiva do teste
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE sample (id INTEGER)"))
    monkeypatch.setattr(main, "api_engine", lambda target: engine)
    app = main.create_app("test")
    sessions = []

    @app.get("/probe")
    def probe(db: Session = Depends(get_session)):
        sessions.append(db)
        db.execute(text("INSERT INTO sample VALUES (1)"))
        return db.scalar(text("SELECT count(*) FROM sample"))

    async def run():
        async with app.router.lifespan_context(app):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                for _ in range(2):
                    assert (await client.get("/probe")).json() == 1
                    assert not sessions[-1].in_transaction()

    asyncio.run(run())
    assert sessions[0] is not sessions[1]


@pytest.fixture
def api_access(migrated):
    conn, _ = migrated
    schema = conn.scalar(text("SELECT current_schema()"))
    assert schema.startswith("test_")
    role = "test_api_" + uuid4().hex
    cfg = Settings(conn.engine.url.database, role, token_urlsafe(32), conn.engine.url.port)
    savepoint = conn.begin_nested()
    try:
        configure(conn, cfg, schema)
        configure(conn, cfg, schema)
        yield conn, role, schema
    finally:
        savepoint.rollback()


def test_crud_and_restrictions(api_access):
    conn, role, schema = api_access
    pid = conn.scalar(text("INSERT INTO projects(name) VALUES ('Exemplo') RETURNING id"))
    conn.exec_driver_sql(f"SET LOCAL ROLE {role}")
    check_access(conn, role, schema)
    assert conn.scalar(text("SELECT id FROM projects")) == pid
    conn.execute(text("SELECT id FROM areas"))
    key = conn.scalar(text("INSERT INTO demands(project_id,status) VALUES (:p,'Planejamento') "
                           "RETURNING id"), {"p": pid})
    conn.execute(text("UPDATE demands SET status='Suspenso',updated_at=now() WHERE id=:id"), {"id": key})
    assert conn.scalar(text("SELECT status FROM demands")) == "Suspenso"
    for statement in (
        "UPDATE demands SET source_item='001'",
        "INSERT INTO demands(project_id, status, source_item) VALUES (1,'Planejamento','001')",
        "UPDATE demands SET created_at=now()",
        "DELETE FROM projects", "INSERT INTO areas(name) VALUES ('TI')",
        "SELECT * FROM alembic_version", "TRUNCATE demands",
    ):
        with pytest.raises(DBAPIError) as error:
            with conn.begin_nested():
                conn.exec_driver_sql(statement)
        assert error.value.orig.sqlstate == "42501"
    assert conn.execute(text("DELETE FROM demands WHERE id=:id"), {"id": key}).rowcount == 1


def test_rejects_excess_access(api_access):
    conn, role, schema = api_access
    conn.exec_driver_sql(f"GRANT UPDATE (source_item) ON demands TO {role}")
    with pytest.raises(RuntimeError, match="colunas"):
        check_access(conn, role, schema)
