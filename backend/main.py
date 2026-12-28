from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

from backend.api_database import api_engine
from backend.auth import router as auth_router
from backend.demands import areas, demands, projects
from backend.http_config import configure_http
from backend.insights import router as insights_router


def create_app(target="dev"):
    @asynccontextmanager
    async def lifespan(app):
        app.state.engine = api_engine(target)
        access = logging.getLogger("uvicorn.access")
        previous = access.disabled
        access.disabled = True
        try:
            yield
        finally:
            access.disabled = previous
            app.state.engine.dispose()

    application = FastAPI(title="Gestão de demandas", lifespan=lifespan)
    configure_http(application)
    application.include_router(auth_router)
    application.include_router(demands)
    application.include_router(projects)
    application.include_router(areas)
    application.include_router(insights_router)

    @application.get("/health")
    def health():
        return {"status": "ok"}

    return application


app = create_app()
