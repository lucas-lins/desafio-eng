"""Provisiona o papel de leitura das views depois das migrations."""
import argparse

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.database import check_target, migration_engine


ROLES = {"test": "desafio_bi_test", "dev": "desafio_bi"}
VIEWS = (
    "vw_carteira_area",
    "vw_concentracao_projeto",
    "vw_qualidade_cadastro",
    "vw_criticidade_demandas",
)


def configure(conn, role, schema="public", *, verify_only=False):
    quote = conn.dialect.identifier_preparer.quote_identifier
    name = quote(role)
    namespace = quote(schema)
    params = {"role": role, "schema": schema}

    exists = conn.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :role"), params)
    if not exists:
        if verify_only:
            raise RuntimeError("Papel de BI ausente.")
        conn.exec_driver_sql(f"CREATE ROLE {name} NOLOGIN")

    # Recusar um papel existente com privilégios administrativos ou herdados.
    safe = conn.scalar(text("""
        SELECT NOT (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole
                    OR rolreplication OR rolbypassrls
                    OR has_schema_privilege(oid, :schema, 'CREATE')
                    OR has_database_privilege(oid, current_database(), 'CREATE')
                    OR EXISTS (SELECT FROM pg_auth_members WHERE member = pg_roles.oid))
        FROM pg_roles WHERE rolname = :role
    """), params)
    if not safe:
        raise RuntimeError("Atributos inesperados no papel de BI.")

    if not verify_only:
        conn.exec_driver_sql(f"GRANT USAGE ON SCHEMA {namespace} TO {name}")
        for view in VIEWS:
            conn.exec_driver_sql(f"GRANT SELECT ON {namespace}.{quote(view)} TO {name}")

    # Verificar também permissões concedidas por coluna ou por PUBLIC.
    objects = conn.execute(text("""
        SELECT c.relname, c.relkind,
               has_table_privilege(:role, c.oid, 'SELECT') AS readable,
               has_any_column_privilege(:role, c.oid, 'SELECT') AS any_read,
               has_table_privilege(:role, c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
               OR has_any_column_privilege(:role, c.oid, 'INSERT,UPDATE,REFERENCES')
               OR has_table_privilege(:role, c.oid, 'SELECT WITH GRANT OPTION') AS excess
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = :schema AND c.relkind IN ('r','p','v','m','f')
    """), params)
    readable = set()
    for row in objects:
        if row.excess or (row.any_read and row.relname not in VIEWS):
            raise RuntimeError("Acesso excessivo no papel de BI.")
        if row.relkind == "v" and row.readable:
            readable.add(row.relname)
    usage = conn.scalar(text("SELECT has_schema_privilege(:role, :schema, 'USAGE')"), params)
    if not usage or readable != set(VIEWS):
        raise RuntimeError("Confira a migration e os acessos às quatro views.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=ROLES)
    parser.add_argument("--verificar", action="store_true")
    args = parser.parse_args()
    engine = migration_engine(args.target)
    try:
        with engine.begin() as conn:
            check_target(conn, args.target)
            configure(conn, ROLES[args.target], verify_only=args.verificar)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    except SQLAlchemyError:
        raise SystemExit("Confira a conexão, as migrations e as permissões administrativas.") from None
    finally:
        engine.dispose()
    print(f"Leitura das quatro views validada em {args.target}.")


if __name__ == "__main__":
    main()
