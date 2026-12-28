from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.api_database import get_session
from backend.models import User
from backend.passwords import hash_password, verify_password
from backend.sessions import SessionUser, create_session, revoke_session, session_user


router = APIRouter(prefix="/auth", tags=["Autenticação"])
COOKIE = "desafio_session"
# Também executar a verificação de senha quando a conta não existir.
DUMMY_HASH = hash_password(token_urlsafe(32))


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9_.-]+$")
    password: SecretStr = Field(min_length=1, max_length=1024)


def require_origin(request: Request):
    # O Swagger e o frontend devem usar a mesma origem da API.
    origin = f"{request.url.scheme}://{request.url.netloc}"
    if request.headers.getlist("origin") != [origin]:
        raise HTTPException(403, "Origem não permitida.")
    if request.url.scheme != "https" and request.url.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise HTTPException(403, "Use HTTPS fora do ambiente local.")


def current_user(request: Request, db: Session = Depends(get_session)) -> SessionUser:
    user = session_user(db, request.cookies.get(COOKIE))
    if user is None:
        raise HTTPException(401, "Sessão ausente ou expirada.")
    return user


@router.post("/login", dependencies=[Depends(require_origin)])
def login(data: Credentials, request: Request, response: Response,
          db: Session = Depends(get_session)) -> SessionUser:
    user = db.scalar(select(User).where(User.username == data.username))
    encoded = user.password_hash if user else DUMMY_HASH
    valid = verify_password(data.password.get_secret_value(), encoded)
    if not valid or not user or not user.is_active:
        raise HTTPException(401, "Usuário ou senha inválidos.")

    # Substituir a sessão deste navegador sem afetar outros dispositivos.
    profile = SessionUser(user.id, user.username, user.role)
    revoke_session(db, request.cookies.get(COOKIE))
    token = create_session(db, user.id)
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", path="/")
    response.headers["Cache-Control"] = "no-store"
    return profile


@router.get("/me")
def me(response: Response, user: SessionUser = Depends(current_user)) -> SessionUser:
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post("/logout", status_code=204, dependencies=[Depends(require_origin)])
def logout(request: Request, db: Session = Depends(get_session)) -> Response:
    revoke_session(db, request.cookies.get(COOKIE))
    db.commit()
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict",
                           secure=request.url.scheme == "https")
    return response
