from secrets import token_urlsafe

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from backend.models import User
from backend.passwords import hash_password, verify_password
from backend.seed_users import SeedError, seed
from backend.tests.test_api_database import api_access as api_access
from backend.tests.test_schema import migrated as migrated, session as session


def test_hash_and_verification():
    password = token_urlsafe(24)
    encoded = hash_password(password)
    assert encoded.startswith("$argon2id$")
    assert encoded != hash_password(password)
    assert verify_password(password, encoded)
    assert not verify_password("incorreta", encoded)
    assert not verify_password(password, "inválido")


def test_seed_is_idempotent(session):
    conn = session.connection()
    passwords = {name: token_urlsafe(20) for name in ("admin", "viewer")}
    assert seed(conn, passwords.get) == 2
    users = session.scalars(select(User)).all()
    assert {u.username: u.role for u in users} == {"admin": "admin", "viewer": "viewer"}
    for user in users:
        assert user.is_active and verify_password(passwords[user.username], user.password_hash)
    before = conn.execute(select(User.__table__).order_by(User.id)).all()
    assert seed(conn, lambda _: pytest.fail("Pediu nova senha")) == 0
    assert before == conn.execute(select(User.__table__).order_by(User.id)).all()


def test_reused_password_rolls_back(session):
    conn = session.connection()
    password = token_urlsafe(24)
    with pytest.raises(SeedError, match="diferentes"):
        with conn.begin_nested():
            seed(conn, lambda _: password)
    assert conn.scalar(select(User.id)) is None


def test_short_password(session):
    with pytest.raises(SeedError, match="15"):
        seed(session.connection(), lambda _: "curta")


def test_inactive_account_is_preserved(session):
    session.add(User(username="admin", role="admin", is_active=False,
                     password_hash=hash_password(token_urlsafe(24))))
    session.flush()
    assert seed(session.connection(), lambda _: token_urlsafe(24)) == 1
    assert session.scalar(select(User.is_active).where(User.username == "admin")) is False


@pytest.mark.parametrize("field,value", [
    ("role", "owner"), ("username", "Admin"), ("username", ""),
    ("password_hash", "texto sem hash"),
])
def test_invalid_user(session, field, value):
    fields = dict(username="teste", role="viewer", password_hash=hash_password(token_urlsafe(24)))
    fields[field] = value
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.add(User(**fields))
            session.flush()
    assert error.value.orig.sqlstate == "23514"


def test_unique_username(session):
    seed(session.connection(), lambda _: token_urlsafe(24))
    with pytest.raises(IntegrityError) as error:
        with session.begin_nested():
            session.add(User(username="admin", role="viewer",
                             password_hash=hash_password(token_urlsafe(24))))
            session.flush()
    assert error.value.orig.sqlstate == "23505"


def test_api_can_only_read_users(api_access):
    conn, role, _ = api_access
    seed(conn, lambda _: token_urlsafe(24))
    conn.exec_driver_sql(f"SET LOCAL ROLE {role}")
    assert len(conn.execute(select(User.password_hash)).all()) == 2
    for statement in ("UPDATE users SET role='admin'", "DELETE FROM users",
                      "INSERT INTO users DEFAULT VALUES"):
        with pytest.raises(DBAPIError) as error:
            with conn.begin_nested():
                conn.execute(text(statement))
        assert error.value.orig.sqlstate == "42501"
