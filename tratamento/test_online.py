from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest

from tratamento import importar, online
from tratamento.test_extract import FIRST, HEADERS, make_excel


@pytest.fixture
def session(monkeypatch):
    client = Mock()
    monkeypatch.setattr(online, "build_opener", lambda *args: client)
    monkeypatch.setattr(online, "dotenv_values", lambda *args, **kwargs: {})
    monkeypatch.setenv("ENGECONSULT_USER", "teste")
    monkeypatch.setenv("ENGECONSULT_PASSWORD", "valor-ficticio")
    monkeypatch.setattr(online, "sleep", Mock())
    return client


def ok():
    return BytesIO(b'{"success":true}')


def test_online_cli(tmp_path, monkeypatch, capsys, session):
    excel = make_excel(tmp_path, HEADERS, [FIRST, FIRST]).read_bytes()
    session.open.side_effect = [ok(), BytesIO(excel), BytesIO()]
    factory = Mock()
    save = Mock(return_value=1)
    monkeypatch.setattr(importar, "app_engine", factory)
    monkeypatch.setattr(importar, "persist_records", save)
    assert importar.main(["--online", "--target", "test"]) == 0
    factory.assert_called_once_with("test")
    assert len(save.call_args.args[1]) == 1
    assert [c.args[0] for c in session.open.call_args_list] == [
        online.SITE + path for path in ("/login", "/download", "/logout")
    ]
    assert session.open.call_args_list[1].kwargs["data"] is None
    assert "Inseridas: 1" in capsys.readouterr().out


@pytest.mark.parametrize("source", [[], ["local.xlsx", "--online"]])
def test_one_source_only(session, source):
    with pytest.raises(SystemExit) as exc:
        importar.main([*source, "--target", "test"])
    assert exc.value.code == 2
    session.open.assert_not_called()


def test_missing_credentials(session, monkeypatch):
    monkeypatch.delenv("ENGECONSULT_PASSWORD")
    with pytest.raises(online.DownloadError):
        online.download_excel()
    session.open.assert_not_called()


@pytest.mark.parametrize("reply", [b'{"success":false}', b"not-json", b'{"success":"false"}'])
def test_login_errors(session, reply, capsys, monkeypatch):
    session.open.return_value = BytesIO(reply)
    factory = Mock()
    monkeypatch.setattr(importar, "app_engine", factory)
    assert importar.main(["--online", "--target", "test"]) == 1
    factory.assert_not_called()
    session.open.assert_called_once()
    message = capsys.readouterr().err
    assert message and "valor-ficticio" not in message and "Traceback" not in message


@pytest.mark.parametrize("status", [302, 401, 403, 404])
def test_no_retry_for_permanent_error(session, status):
    session.open.side_effect = HTTPError(online.SITE, status, "erro", {}, None)
    with pytest.raises(online.DownloadError):
        online.download_excel()
    session.open.assert_called_once()
    assert online.NoRedirect().redirect_request(None) is None


def test_transient_download_errors(session, tmp_path):
    excel = make_excel(tmp_path, HEADERS, [FIRST]).read_bytes()
    session.open.side_effect = [
        ok(), HTTPError(online.SITE, 503, "erro", {}, None),
        URLError("rede"), BytesIO(excel), BytesIO()
    ]
    assert online.download_excel() == excel
    assert [c.args[0] for c in online.sleep.call_args_list] == [1, 1]


def test_retry_limit(session):
    session.open.side_effect = TimeoutError()
    with pytest.raises(online.DownloadError):
        online.download_excel()
    assert session.open.call_count == 3


def test_html_instead_of_excel(session, monkeypatch):
    session.open.side_effect = [ok(), BytesIO(b"<html>login</html>"), BytesIO()]
    factory = Mock()
    monkeypatch.setattr(importar, "app_engine", factory)
    assert importar.main(["--online", "--target", "test"]) == 1
    factory.assert_not_called()
    assert session.open.call_args.args[0] == online.SITE + "/logout"
