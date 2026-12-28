import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException


logger = logging.getLogger("uvicorn.error.api")
CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden",
    404: "not_found", 405: "method_not_allowed", 409: "conflict",
    422: "validation_error", 500: "internal_error", 503: "service_unavailable",
}


def error(status, detail, headers=None):
    return JSONResponse(status_code=status, headers=headers, content={
        "code": CODES.get(status, "http_error"), "detail": detail,
    })


def configure_http(app: FastAPI):
    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        return error(422, "Dados de entrada inválidos.")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        detail = {
            404: "Recurso não encontrado.",
            405: "Método não permitido.",
        }.get(exc.status_code, "Não foi possível processar a requisição.")
        if isinstance(exc, HTTPException) and exc.status_code < 500 and isinstance(exc.detail, str):
            detail = exc.detail
        if exc.status_code == 503:
            detail = "Serviço temporariamente indisponível."
        return error(exc.status_code, detail, exc.headers)

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        start = perf_counter()
        request_id = uuid4().hex
        try:
            response = await call_next(request)
        except SQLAlchemyError:
            response = error(503, "Serviço temporariamente indisponível.")
        except Exception:
            response = error(500, "Erro interno da aplicação.")

        response.headers["X-Request-ID"] = request_id
        if response.status_code >= 400:
            response.headers["Cache-Control"] = "no-store"
        route = getattr(request.scope.get("route"), "path", "unknown")
        method = request.method
        if method not in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}:
            method = "OTHER"
        level = logging.ERROR if response.status_code >= 500 else logging.INFO
        logger.log(level, "request_id=%s method=%s route=%s status=%d duration_ms=%.1f",
                   request_id, method, route, response.status_code, (perf_counter() - start) * 1000)
        return response
