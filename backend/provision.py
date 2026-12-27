import argparse

import psycopg
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.app_database import app_engine, read_app_settings
from backend.database import check_target, migration_engine


def privileges_ok(conn, role):
    return conn.scalar(text("""
        SELECT rolcanlogin AND NOT (
            rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls
            OR has_schema_privilege(oid, 'public', 'CREATE')
            OR has_database_privilege(oid, current_database(), 'CREATE')
            OR EXISTS (SELECT 1 FROM pg_auth_members WHERE member = pg_roles.oid)
        ) AND has_schema_privilege(oid, 'public', 'USAGE')
        AND NOT has_table_privilege(oid, 'public.alembic_version',
                                    'INSERT, UPDATE, DELETE, TRUNCATE')
        AND NOT EXISTS (
            SELECT 1 FROM (VALUES ('public.projects'), ('public.areas'), ('public.demands')) t(tab)
            WHERE NOT has_table_privilege(pg_roles.oid, tab, 'SELECT')
               OR NOT has_table_privilege(pg_roles.oid, tab, 'INSERT')
               OR has_table_privilege(pg_roles.oid, tab, 'UPDATE, DELETE, TRUNCATE')
        )
        FROM pg_roles WHERE rolname = :role
    """), {"role": role})


def provision(target):
    cfg = read_app_settings(target)
    engine = migration_engine(target)
    try:
        with engine.begin() as conn:
            check_target(conn, target)
            if (conn.engine.url.database, conn.engine.url.port) != (cfg.database, cfg.port):
                raise RuntimeError("Instância inesperada")
            if not conn.scalar(text("SELECT to_regclass('public.demands') IS NOT NULL")):
                raise RuntimeError("Aplique a migration no destino antes de provisionar")
            exists = conn.scalar(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname=:r)"),
                                 {"r": cfg.username})
            if not exists:
                raw = conn.connection.driver_connection
                verifier = raw.pgconn.encrypt_password(
                    cfg.password.encode(), cfg.username.encode(), b"scram-sha-256"
                ).decode("ascii")
                role = sql.Identifier(cfg.username)
                with raw.cursor() as cur:
                    cur.execute(sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                        "NOREPLICATION NOBYPASSRLS PASSWORD {}"
                    ).format(role, sql.Literal(verifier)))
                    cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}")
                                .format(sql.Identifier(cfg.database), role))
                    cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
                    cur.execute(sql.SQL(
                        "GRANT SELECT, INSERT ON public.projects, public.areas, public.demands TO {}"
                    ).format(role))
            if not privileges_ok(conn, cfg.username):
                raise RuntimeError("Permissões diferentes das previstas para a carga")
    finally:
        engine.dispose()


def verify(target):
    cfg = read_app_settings(target)
    engine = app_engine(target)
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT current_database(), current_user")).one()
            if tuple(row) != (cfg.database, cfg.username) or not privileges_ok(conn, cfg.username):
                raise RuntimeError("Conta ou permissões inesperadas")
            conn.execute(text("SELECT id FROM public.demands LIMIT 0"))
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=("test", "dev"))
    parser.add_argument("--verificar", action="store_true")
    args = parser.parse_args()
    try:
        if not args.verificar:
            provision(args.target)
        verify(args.target)
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from None
    except (OSError, psycopg.Error, SQLAlchemyError):
        raise SystemExit("Falha no PostgreSQL. Confira serviço, migration e credenciais locais.") from None
    print(f"Conexão e permissões da carga validadas em {args.target}.")


if __name__ == "__main__":
    main()
