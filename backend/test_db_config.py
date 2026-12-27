import pytest

from backend.db_config import settings_for


@pytest.fixture
def values():
    return {
        "POSTGRES_DB": "exemplo", "POSTGRES_USER": "autor",
        "POSTGRES_PASSWORD": "ficticia@%dev", "POSTGRES_PORT": "5432",
        "POSTGRES_TEST_DB": "exemplo_test", "POSTGRES_TEST_USER": "teste",
        "POSTGRES_TEST_PASSWORD": "ficticia@%teste", "POSTGRES_TEST_PORT": "15432",
    }


def test_targets(values):
    dev = settings_for("dev", values)
    test = settings_for("test", values)
    assert (dev.database, dev.username, dev.port) == ("exemplo", "autor", 5432)
    assert (test.database, test.username, test.port) == ("exemplo_test", "teste", 15432)
    assert test.password == values["POSTGRES_TEST_PASSWORD"]
    assert dev.password not in repr(dev) and test.password not in repr(test)


@pytest.mark.parametrize("target", ["", "prod"])
def test_unknown_target(values, target):
    with pytest.raises(ValueError):
        settings_for(target, values)


@pytest.mark.parametrize("port", ["5432", "0", "65536", "x"])
def test_bad_test_port(values, port):
    values["POSTGRES_TEST_PORT"] = port
    with pytest.raises(ValueError):
        settings_for("test", values)


def test_missing_secret(values):
    del values["POSTGRES_TEST_PASSWORD"]
    with pytest.raises(ValueError, match="POSTGRES_TEST_PASSWORD"):
        settings_for("test", values)


def test_local_only(values):
    values["DB_HOST"] = "externo.invalid"
    with pytest.raises(ValueError):
        settings_for("dev", values)


def test_compose_defaults(values):
    del values["POSTGRES_PORT"]
    values["POSTGRES_TEST_PORT"] = ""
    assert settings_for("dev", values).port == 5432
    assert settings_for("test", values).port == 15432


def test_empty_password(values):
    values["POSTGRES_PASSWORD"] = "  "
    with pytest.raises(ValueError, match="POSTGRES_PASSWORD"):
        settings_for("dev", values)
