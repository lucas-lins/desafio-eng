from fastapi import APIRouter, Depends, HTTPException, Request

from backend.auth import current_user, require_origin
from backend.sessions import SessionUser


def require_access(request: Request, user: SessionUser = Depends(current_user)) -> SessionUser:
    if request.method in {"GET", "HEAD"} and user.role in {"viewer", "admin"}:
        return user
    if request.method in {"POST", "PATCH", "PUT", "DELETE"} and user.role == "admin":
        require_origin(request)
        return user
    raise HTTPException(403, "Operação não permitida para este perfil.")


def protected_router(prefix: str, tag: str) -> APIRouter:
    return APIRouter(prefix=prefix, tags=[tag], dependencies=[Depends(require_access)])
