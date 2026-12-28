from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.api_database import api_engine
from backend.auth import router as auth_router
from backend.demands import areas, demands, projects


def create_app(target="dev"):
    @asynccontextmanager
    async def lifespan(app):
        app.state.engine = api_engine(target)
        try:
            yield
        finally:
            app.state.engine.dispose()

    application = FastAPI(title="Gestão de demandas", lifespan=lifespan)
    application.include_router(auth_router)
    application.include_router(demands)
    application.include_router(projects)
    application.include_router(areas)

    @application.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # Evitar que a validação devolva senhas ou o corpo original.
        return JSONResponse(status_code=422, content={"detail": "Dados de entrada inválidos."})

    @application.get("/health")
    def health():
        return {"status": "ok"}

    return application


app = create_app()
