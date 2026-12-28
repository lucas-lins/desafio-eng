import os
from pathlib import Path

from dotenv import dotenv_values
from fastapi import Request
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

from backend.db_config import settings_for

def api_settings(target, values):
    if target not in ("dev", "test"):
        raise ValueError("Escolha dev ou test")
    test = target == "test"
    prefix = "POSTGRES_TEST_" if test else "POSTGRES_"
    key = "API_TEST_PASSWORD" if test else "API_PASSWORD"
    role = "desafio_api_test" if test else "desafio_api"
    password = values.get(key)
    if not password or not password.strip():
        raise ValueError(f"Preencha {key}")
    if role == values.get(prefix + "USER"):
        raise ValueError("Use uma conta separada para a API")
    for other in ("POSTGRES_PASSWORD", "POSTGRES_TEST_PASSWORD", "APP_PASSWORD",
                  "APP_TEST_PASSWORD", "API_PASSWORD", "API_TEST_PASSWORD"):
        if other != key and values.get(other) == password:
            raise ValueError("Separe as senhas dos serviços e ambientes")
    return settings_for(target, {**values, prefix + "USER": role, prefix + "PASSWORD": password})


def read_api_settings(target):
    path = Path(__file__).resolve().parents[1] / ".env"
    return api_settings(target, {**dotenv_values(path, interpolate=False), **os.environ})


def api_engine(target):
    host = "127.0.0.1" if target == "test" else os.getenv("API_DB_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "db"}:
        raise ValueError("API_DB_HOST inválido")
    cfg = read_api_settings(target)
    url = URL.create("postgresql+psycopg", username=cfg.username, password=cfg.password,
                     host=host, port=cfg.port, database=cfg.database)
    return create_engine(url, hide_parameters=True, pool_pre_ping=True,
                         connect_args={"connect_timeout": 5})


def get_session(request: Request):
    with Session(request.app.state.engine) as session:
        yield session
