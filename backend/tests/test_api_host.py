import pytest

from backend import api_database


@pytest.mark.parametrize("target,host,expected,port", [
    ("dev", None, "127.0.0.1", 5432),
    ("dev", "db", "db", 5432),
    ("test", "db", "127.0.0.1", 15432),
])
def test_api_endpoint(monkeypatch, target, host, expected, port):
    def settings(name):
        return api_database.api_settings(name, {
            "POSTGRES_DB": "dev", "POSTGRES_TEST_DB": "test",
            "API_PASSWORD": "example-dev", "API_TEST_PASSWORD": "example-test",
        })

    monkeypatch.setattr(api_database, "read_api_settings", settings)
    if host is None:
        monkeypatch.delenv("API_DB_HOST", raising=False)
    else:
        monkeypatch.setenv("API_DB_HOST", host)
    engine = api_database.api_engine(target)
    try:
        assert engine.url.host == expected
        assert engine.url.port == port
        assert engine.url.username == ("desafio_api_test" if target == "test" else "desafio_api")
    finally:
        engine.dispose()


def test_unexpected_host(monkeypatch):
    monkeypatch.setenv("API_DB_HOST", "other")
    with pytest.raises(ValueError, match="API_DB_HOST"):
        api_database.api_engine("dev")
