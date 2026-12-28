"""Prepara a conta técnica da API, separada dos usuários da aplicação."""
import argparse

import psycopg
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.api_database import api_engine, read_api_settings
from backend.database import check_target, migration_engine
from backend.provision_bi import VIEWS

READABLE = ("projects", "areas", "demands", "users", "sessions", *VIEWS)


# O ITEM é atribuído somente pela importação. O banco gera o ID e a data de criação
EDITABLE = (
    "project_id", "area_id", "status", "impact", "urgency", "effort", "source_priority",
    "exclusive", "estimated_days", "start_date", "end_date", "progress_pct",
    "objective", "requester", "assignee", "notes",
)


def check_access(conn, role, schema="public"):
    params = {"role": role, "schema": schema}
    safe = conn.scalar(text("""
        SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication
            OR rolbypassrls OR has_schema_privilege(oid, :schema, 'CREATE')
            OR has_database_privilege(oid, current_database(), 'CREATE')
            OR EXISTS (SELECT FROM pg_auth_members WHERE member = pg_roles.oid))
            AND has_schema_privilege(oid, :schema, 'USAGE')
        FROM pg_roles WHERE rolname = :role
    """), params)
    if not safe:
        raise RuntimeError("Atributos inesperados na conta da API")
    tables = conn.execute(text("""
        SELECT c.relname,
            has_table_privilege(:role, c.oid, 'SELECT') AS readable,
            has_any_column_privilege(:role, c.oid, 'SELECT') AS any_read,
            has_table_privilege(:role, c.oid, 'DELETE') AS removable,
            has_table_privilege(:role, c.oid, 'TRUNCATE,REFERENCES,TRIGGER') OR
            has_any_column_privilege(:role, c.oid, 'REFERENCES') AS extra
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = :schema AND c.relkind IN ('r','p','m','v','f')
    """), params)
    allowed = set(READABLE)
    found = set()
    for row in tables:
        if (row.extra or row.removable != (row.relname in ("demands", "sessions"))
                or row.any_read != (row.relname in allowed)):
            raise RuntimeError("Permissões inesperadas nas tabelas da API")
        if row.readable:
            found.add(row.relname)
    if found != allowed:
        raise RuntimeError("Confira as tabelas e permissões de leitura da API")
    columns = conn.execute(text("""
        SELECT c.relname, a.attname,
               has_column_privilege(:role, c.oid, a.attnum, 'INSERT') AS can_insert,
               has_column_privilege(:role, c.oid, a.attnum, 'UPDATE') AS can_update
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid
        WHERE n.nspname = :schema AND c.relkind IN ('r','p','m','v','f')
          AND a.attnum > 0 AND NOT a.attisdropped
    """), params)
    for row in columns:
        editable = row.relname == "demands" and row.attname in EDITABLE
        update = editable or (row.relname == "demands" and row.attname == "updated_at")
        session_field = row.relname == "sessions" and row.attname in (
            "user_id", "token_hash", "expires_at"
        )
        if row.can_insert != (editable or session_field) or row.can_update != update:
            raise RuntimeError("Permissões inesperadas nas colunas da API")


def configure(conn, cfg, schema="public"):
    raw = conn.connection.driver_connection
    role = sql.Identifier(cfg.username)
    with raw.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (cfg.username,))
        if cur.fetchone() is None:
            verifier = raw.pgconn.encrypt_password(
                cfg.password.encode(), cfg.username.encode(), b"scram-sha-256"
            ).decode("ascii")
            cur.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(role, sql.Literal(verifier)))
        cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(cfg.database), role))
        cur.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(schema), role))
        for table in READABLE:
            cur.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(sql.Identifier(schema, table), role))
        # O logout remove a sessão. A API não pode estender a validade por UPDATE.
        cur.execute(sql.SQL("GRANT INSERT (user_id, token_hash, expires_at), DELETE ON {} TO {}")
                    .format(sql.Identifier(schema, "sessions"), role))
        fields = sql.SQL(", ").join(map(sql.Identifier, EDITABLE))
        cur.execute(sql.SQL("GRANT INSERT ({}), UPDATE ({}, updated_at), DELETE ON {} TO {}")
                    .format(fields, fields, sql.Identifier(schema, "demands"), role))
    check_access(conn, cfg.username, schema)


def run(target, verify_only):
    cfg = read_api_settings(target)
    if not verify_only:
        admin = migration_engine(target)
        try:
            with admin.begin() as conn:
                check_target(conn, target)
                if (admin.url.database, admin.url.port) != (cfg.database, cfg.port):
                    raise RuntimeError("Destino inesperado")
                configure(conn, cfg)
        finally:
            admin.dispose()
    engine = api_engine(target)
    try:
        with engine.connect() as conn:
            identity = conn.execute(text("SELECT current_database(), current_user")).one()
            if tuple(identity) != (cfg.database, cfg.username):
                raise RuntimeError("Conexão inesperada")
            check_access(conn, cfg.username)
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("dev", "test"))
    parser.add_argument("--verificar", action="store_true")
    args = parser.parse_args()
    try:
        run(args.target, args.verificar)
    except (ValueError, RuntimeError, OSError, SQLAlchemyError, psycopg.Error):
        raise SystemExit("Confira as credenciais locais, as migrations e as permissões da API.") from None
    print(f"Conexão e permissões da API validadas em {args.target}.")


if __name__ == "__main__":
    main()
