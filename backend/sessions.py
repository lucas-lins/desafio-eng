from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
import os
from pathlib import Path
from secrets import token_urlsafe

from dotenv import dotenv_values
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from backend.models import AuthSession, User


@dataclass(frozen=True)
class SessionUser:
    id: int
    username: str
    role: str


def session_lifetime() -> timedelta:
    path = Path(__file__).resolve().parents[1] / ".env"
    value = os.getenv("SESSION_MINUTES")
    if value is None:
        value = dotenv_values(path, interpolate=False).get("SESSION_MINUTES", "30")
    if not value or not value.isdecimal() or not 1 <= int(value) <= 1440:
        raise ValueError("SESSION_MINUTES deve estar entre 1 e 1440.")
    return timedelta(minutes=int(value))


def _digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def create_session(db: Session, user_id: int) -> str:
    # O login confirma a transação antes de enviar o cookie.
    lifetime = session_lifetime()
    token = token_urlsafe(32)
    now = func.statement_timestamp()
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    db.execute(insert(AuthSession).values(
        user_id=user_id, token_hash=_digest(token), expires_at=now + lifetime
    ))
    return token


def session_user(db: Session, token: str | None) -> SessionUser | None:
    if not token:
        return None
    # Consultar o perfil atual sem carregar o hash da senha.
    query = (select(User.id, User.username, User.role)
             .join(AuthSession, AuthSession.user_id == User.id)
             .where(AuthSession.token_hash == _digest(token),
                    AuthSession.expires_at > func.statement_timestamp(),
                    User.is_active.is_(True)))
    row = db.execute(query).one_or_none()
    return SessionUser(*row) if row else None


def revoke_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _digest(token)))
