import argparse
from getpass import getpass, GetPassWarning
import warnings

from argon2.exceptions import HashingError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from backend.database import check_target, migration_engine
from backend.models import User
from backend.passwords import hash_password, verify_password


ACCOUNTS = ("admin", "viewer")


class SeedError(ValueError):
    pass


def prompt(username):
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        password = getpass(f"Senha para {username}: ")
        if password != getpass("Confirme a senha: "):
            raise SeedError("As senhas informadas não coincidem.")
    return password


def seed(conn, ask=prompt):
    accounts = conn.execute(select(User.username, User.role, User.password_hash)
                            .where(User.username.in_(ACCOUNTS))).all()
    existing = {row.username: row.password_hash for row in accounts}
    if any(row.username != row.role for row in accounts):
        raise SeedError("Uma conta existente possui outro perfil. Confira os cadastros.")

    created = 0
    for name in ACCOUNTS:
        if name in existing:
            continue
        password = ask(name)
        if len(password.strip()) < 15:
            raise SeedError("Use pelo menos 15 caracteres por senha.")
        if any(verify_password(password, encoded) for encoded in existing.values()):
            raise SeedError("Escolha senhas diferentes para cada perfil.")
        encoded = hash_password(password)
        conn.execute(User.__table__.insert().values(username=name, role=name, password_hash=encoded))
        existing[name] = encoded
        created += 1
    return created


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("test", "dev"))
    args = parser.parse_args()
    try:
        engine = migration_engine(args.target)
        try:
            with engine.begin() as conn:
                check_target(conn, args.target)
                count = seed(conn)
        finally:
            engine.dispose()
    except (EOFError, GetPassWarning, KeyboardInterrupt):
        raise SystemExit("Cadastro interrompido. Use um terminal com entrada oculta.") from None
    except SeedError as exc:
        raise SystemExit(str(exc)) from None
    except (ValueError, SQLAlchemyError, OSError, HashingError, RuntimeError):
        raise SystemExit("Cadastro não confirmado. Confira a conexão e a migration.") from None
    print(f"Contas criadas em {args.target}: {count}. Contas existentes preservadas.")


if __name__ == "__main__":
    main()
