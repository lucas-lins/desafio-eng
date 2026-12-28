from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.api_database import api_engine


def create_app(target="dev"):
    @asynccontextmanager
    async def lifespan(app):
        app.state.engine = api_engine(target)
        try:
            yield
        finally:
            app.state.engine.dispose()

    application = FastAPI(title="Gestão de demandas", lifespan=lifespan)

    @application.get("/health")
    def health():
        return {"status": "ok"}

    return application


app = create_app()
