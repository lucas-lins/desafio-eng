from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend.provision_bi import VIEWS, configure
from backend.tests.test_schema import migrated as migrated


@pytest.fixture
def access(migrated):
    conn, _ = migrated
    schema = conn.scalar(text("SELECT current_schema()"))
    assert schema.startswith("test_")
    role = "test_bi_" + uuid4().hex
    savepoint = conn.begin_nested()
    try:
        yield conn, role, schema
    finally:
        savepoint.rollback()


def test_verify_does_not_create_role(access):
    conn, role, schema = access
    with pytest.raises(RuntimeError, match="ausente"):
        configure(conn, role, schema, verify_only=True)
    assert not conn.scalar(text("SELECT 1 FROM pg_roles WHERE rolname=:r"), {"r": role})


def test_read_only_views(access):
    conn, role, schema = access
    configure(conn, role, schema)
    configure(conn, role, schema)
    configure(conn, role, schema, verify_only=True)
    conn.exec_driver_sql(f"SET LOCAL ROLE {role}")
    for view in VIEWS:
        conn.exec_driver_sql(f"SELECT * FROM {schema}.{view} LIMIT 1")
    for table in ("demands", "areas", "projects", "alembic_version"):
        with pytest.raises(DBAPIError) as exc:
            with conn.begin_nested():
                conn.exec_driver_sql(f"SELECT * FROM {schema}.{table} LIMIT 0")
        assert exc.value.orig.sqlstate == "42501"


@pytest.mark.parametrize("grant", [
    "SELECT ON demands",
    "SELECT (assignee) ON demands",
    "UPDATE ON vw_criticidade_demandas",
    "SELECT ON vw_carteira_area WITH GRANT OPTION",
])
def test_unexpected_privilege(access, grant):
    conn, role, schema = access
    configure(conn, role, schema)
    privilege, _, option = grant.partition(" WITH ")
    suffix = " WITH " + option if option else ""
    conn.exec_driver_sql(f"GRANT {privilege} TO {role}{suffix}")
    with pytest.raises(RuntimeError, match="excessivo"):
        configure(conn, role, schema, verify_only=True)


def test_missing_grant(access):
    conn, role, schema = access
    configure(conn, role, schema)
    conn.exec_driver_sql(f"REVOKE SELECT ON vw_carteira_area FROM {role}")
    with pytest.raises(RuntimeError, match="migration"):
        configure(conn, role, schema, verify_only=True)
    configure(conn, role, schema)


def test_login_role_is_rejected(access):
    conn, role, schema = access
    conn.exec_driver_sql(f"CREATE ROLE {role} LOGIN")
    with pytest.raises(RuntimeError, match="Atributos"):
        configure(conn, role, schema)
