import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine

from backend.db_config import settings_for


def app_settings(target, values):
    if target not in ("dev", "test"):
        raise ValueError("Escolha dev ou test")
    prefix = "POSTGRES_TEST_" if target == "test" else "POSTGRES_"
    key = "APP_TEST_PASSWORD" if target == "test" else "APP_PASSWORD"
    secret = values.get(key)
    if not secret or not secret.strip():
        raise ValueError(f"Preencha {key}")
    if secret in (values.get("POSTGRES_PASSWORD"), values.get("POSTGRES_TEST_PASSWORD")):
        raise ValueError("Separe as senhas de aplicação e administração")
    if secret == values.get("APP_PASSWORD" if target == "test" else "APP_TEST_PASSWORD"):
        raise ValueError("Use senhas diferentes nos dois ambientes")
    role = "desafio_app_test" if target == "test" else "desafio_app"
    if role == values.get(prefix + "USER"):
        raise ValueError("O administrador não pode ser o usuário da aplicação")
    return settings_for(target, {
        **values, prefix + "USER": role, prefix + "PASSWORD": secret,
    })


def read_app_settings(target):
    env = Path(__file__).resolve().parents[1] / ".env"
    return app_settings(target, {**dotenv_values(env, interpolate=False), **os.environ})


def app_engine(target):
    cfg = read_app_settings(target)
    url = URL.create("postgresql+psycopg", username=cfg.username, password=cfg.password,
                     host="127.0.0.1", port=cfg.port, database=cfg.database)
    return create_engine(url, hide_parameters=True, echo=False,
                         connect_args={"connect_timeout": 5})
