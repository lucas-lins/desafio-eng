from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True)
class Settings:
    database: str
    username: str
    password: str = field(repr=False)
    port: int


def settings_for(target: str, values: Mapping[str, str | None]) -> Settings:
    if target not in ("dev", "test"):
        raise ValueError("Escolha dev ou test")
    if values.get("DB_HOST", "127.0.0.1") != "127.0.0.1":
        raise ValueError("Use a conexão local para as migrations")

    def required(key: str) -> str:
        value = values.get(key)
        if not value or not value.strip():
            raise ValueError(f"Variável ausente ou vazia: {key}")
        return value

    ports = {}
    for name, key, default in (("dev", "POSTGRES_PORT", "5432"),
                               ("test", "POSTGRES_TEST_PORT", "15432")):
        raw = values.get(key) or default
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 5 or not 1 <= int(raw) <= 65535:
            raise ValueError(f"Porta inválida: {key}")
        ports[name] = int(raw)
    if ports["dev"] == ports["test"]:
        raise ValueError("Separe as portas de desenvolvimento e teste")

    prefix = "POSTGRES_TEST_" if target == "test" else "POSTGRES_"
    return Settings(required(prefix + "DB"), required(prefix + "USER"),
                    required(prefix + "PASSWORD"), ports[target])
