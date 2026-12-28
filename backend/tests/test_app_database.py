import pytest

from backend.app_database import app_settings

@pytest.fixture
def values():
    return dict(POSTGRES_DB="amostra", POSTGRES_TEST_DB="amostra_test",
                POSTGRES_PASSWORD="exemplo-admin", POSTGRES_TEST_PASSWORD="exemplo-admin-test",
                APP_PASSWORD="exemplo-carga", APP_TEST_PASSWORD="exemplo-carga-test")


@pytest.mark.parametrize("target,role,port", [
    ("dev", "desafio_app", 5432), ("test", "desafio_app_test", 15432),
])
def test_role(values, target, role, port):
    cfg = app_settings(target, values)
    assert (cfg.username, cfg.port) == (role, port)
    assert cfg.password == values["APP_PASSWORD" if target == "dev" else "APP_TEST_PASSWORD"]
    assert cfg.password not in repr(cfg)


@pytest.mark.parametrize("value", ["", " ", "exemplo-admin", "exemplo-admin-test", "exemplo-carga"])
def test_invalid_secret(values, value):
    values["APP_TEST_PASSWORD"] = value
    with pytest.raises(ValueError):
        app_settings("test", values)


def test_no_admin_fallback(values):
    del values["APP_PASSWORD"]
    with pytest.raises(ValueError, match="APP_PASSWORD"):
        app_settings("dev", values)


def test_reject_admin_role(values):
    values["POSTGRES_USER"] = "desafio_app"
    with pytest.raises(ValueError):
        app_settings("dev", values)


def test_invalid_target(values):
    with pytest.raises(ValueError):
        app_settings("prod", values)
