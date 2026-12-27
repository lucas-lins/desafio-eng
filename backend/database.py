import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine, text
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from backend.db_config import settings_for


class Base(DeclarativeBase):
    pass


def read_settings(target):
    # A raiz é fixa. Não procurar arquivos .env em diretórios superiores.
    path = Path(__file__).resolve().parents[1] / ".env"
    values = {**dotenv_values(path, interpolate=False), **os.environ}
    return settings_for(target, values)


def migration_engine(target: str):
    cfg = read_settings(target)
    # URL.create preserva caracteres como @ e % na senha sem concatenar uma URL.
    url = URL.create("postgresql+psycopg", username=cfg.username,
                     password=cfg.password, host="127.0.0.1",
                     port=cfg.port, database=cfg.database)
    return create_engine(url, echo=False, hide_parameters=True,
                         poolclass=NullPool, connect_args={"connect_timeout": 5})


def check_target(conn, target: str):
    cfg = read_settings(target)
    actual = conn.execute(text("SELECT current_database(), current_user")).one()
    if conn.engine.url.port != cfg.port or tuple(actual) != (cfg.database, cfg.username):
        raise RuntimeError("Banco, usuário ou porta inesperados")
