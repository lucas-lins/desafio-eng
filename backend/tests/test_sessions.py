from datetime import timedelta
from secrets import token_urlsafe

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from backend.models import AuthSession, User
from backend.passwords import hash_password
from backend.sessions import create_session, revoke_session, session_lifetime, session_user
from backend.tests.test_api_database import api_access as api_access
from backend.tests.test_schema import migrated as migrated, session as session


@pytest.fixture
def user(session):
    account = User(username="demo", role="viewer", password_hash=hash_password(token_urlsafe(24)))
    session.add(account)
    session.flush()
    return account


def test_default_expiry(monkeypatch):
    monkeypatch.delenv("SESSION_MINUTES", raising=False)
    monkeypatch.setattr("backend.sessions.dotenv_values", lambda *args, **kwargs: {})
    assert session_lifetime() == timedelta(minutes=30)


@pytest.mark.parametrize("invalid", ["0", "-5", "1441", "abc"])
def test_invalid_expiry(monkeypatch, invalid):
    monkeypatch.setenv("SESSION_MINUTES", invalid)
    with pytest.raises(ValueError):
        session_lifetime()


def test_token_and_fixed_expiry(session, user, monkeypatch):
    monkeypatch.setenv("SESSION_MINUTES", "15")
    token = create_session(session, user.id)
    saved = session.scalars(select(AuthSession)).one()
    assert saved.token_hash != token and len(saved.token_hash) == 64
    assert saved.expires_at - saved.created_at == timedelta(minutes=15)
    expiry = saved.expires_at
    assert session_user(session, token).username == user.username
    assert session_user(session, saved.token_hash) is None
    session.refresh(saved)
    assert saved.expires_at == expiry


def test_unknown_token(session):
    for token in (None, "", token_urlsafe(32)):
        assert session_user(session, token) is None
        revoke_session(session, token)


def test_logout_is_independent(session, user):
    first = create_session(session, user.id)
    other = create_session(session, user.id)
    revoke_session(session, first)
    revoke_session(session, first)
    assert session_user(session, first) is None
    assert session_user(session, other).id == user.id


def test_role_change_and_deactivation(session, user):
    token = create_session(session, user.id)
    assert session_user(session, token).role == "viewer"
    user.role = "admin"
    session.flush()
    assert session_user(session, token).role == "admin"
    user.is_active = False
    session.flush()
    assert session_user(session, token) is None


def test_expired_token_and_cleanup(session, user):
    old = create_session(session, user.id)
    session.execute(text("""
        UPDATE sessions SET created_at = now() - interval '2 hours',
                            expires_at = now() - interval '1 hour'
    """))
    assert session_user(session, old) is None
    fresh = create_session(session, user.id)
    assert session_user(session, fresh).id == user.id
    assert len(session.scalars(select(AuthSession.id)).all()) == 1


def test_rollback_and_user_deletion(session, user):
    nested = session.begin_nested()
    token = create_session(session, user.id)
    nested.rollback()
    assert session_user(session, token) is None
    create_session(session, user.id)
    session.delete(user)
    session.flush()
    assert session.scalar(select(AuthSession.id)) is None


def test_api_session_permissions(api_access):
    conn, role, _ = api_access
    uid = conn.scalar(User.__table__.insert().values(
        username="demo", role="viewer", password_hash=hash_password(token_urlsafe(24))
    ).returning(User.id))
    conn.exec_driver_sql(f"SET LOCAL ROLE {role}")
    with Session(conn, join_transaction_mode="create_savepoint") as db:
        token = create_session(db, uid)
        db.commit()
        assert session_user(db, token).id == uid
        with pytest.raises(DBAPIError) as error:
            with db.begin_nested():
                db.execute(text("UPDATE sessions SET expires_at = now() + interval '1 day'"))
        assert error.value.orig.sqlstate == "42501"
        revoke_session(db, token)
        db.commit()
        assert session_user(db, token) is None
