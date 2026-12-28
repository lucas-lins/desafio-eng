from unittest.mock import Mock

import pytest

from tratamento import importar
from tratamento.test_extract import FIRST, HEADERS, SECOND, make_excel


@pytest.fixture
def engine(monkeypatch):
    factory = Mock()
    monkeypatch.setattr(importar, "app_engine", factory)
    return factory


@pytest.mark.parametrize("target", ["test", "dev"])
def test_summary_and_target(tmp_path, monkeypatch, capsys, engine, target):
    path = make_excel(tmp_path, HEADERS, [FIRST, FIRST, SECOND])
    save = Mock(return_value=1)
    monkeypatch.setattr(importar, "persist_records", save)
    assert importar.main([str(path), "--target", target]) == 0
    engine.assert_called_once_with(target)
    engine.return_value.dispose.assert_called_once_with()
    save.assert_called_once_with(engine.return_value, importar.prepare_records(path))
    output = capsys.readouterr()
    assert output.err == ""
    assert output.out.strip() == (
        f"Destino: {target} | ITEMs únicos: 2 | Inseridas: 1 | Já existentes: 1"
    )


@pytest.mark.parametrize("args", [[], ["--target", "outro"]])
def test_explicit_target(args, engine):
    with pytest.raises(SystemExit) as result:
        importar.main(["exemplo.xlsx", *args])
    assert result.value.code == 2
    engine.assert_not_called()


def test_empty_file(tmp_path, capsys, engine):
    path = make_excel(tmp_path, HEADERS, [])
    assert importar.main([str(path), "--target", "test"]) == 0
    assert "ITEMs únicos: 0 | Inseridas: 0 | Já existentes: 0" in capsys.readouterr().out
    engine.assert_not_called()


def test_missing_file(tmp_path, capsys, engine):
    path = tmp_path / "privado.xlsx"
    assert importar.main([str(path), "--target", "test"]) == 1
    output = capsys.readouterr()
    assert output.err and path.name not in output.err and not output.out
    engine.assert_not_called()


def test_invalid_sheet(tmp_path, capsys, engine):
    path = make_excel(tmp_path, HEADERS, [FIRST], title="Outra")
    assert importar.main([str(path), "--target", "test"]) == 1
    assert "Aba Projetos ausente" in capsys.readouterr().err
    engine.assert_not_called()


def test_conflict_before_connection(tmp_path, capsys, engine):
    other = FIRST.copy()
    other[HEADERS.index("PROGRESSO %")] = "8%"
    path = make_excel(tmp_path, HEADERS, [FIRST, other])
    assert importar.main([str(path), "--target", "test"]) == 1
    error = capsys.readouterr().err
    assert error and "101" not in error and "Projeto Alfa" not in error
    engine.assert_not_called()


@pytest.mark.parametrize("stage", ["config", "save"])
def test_error_output(tmp_path, monkeypatch, capsys, engine, stage):
    path = make_excel(tmp_path, HEADERS, [FIRST])
    error = RuntimeError("segredo-sintetico")
    if stage == "config":
        engine.side_effect = error
    monkeypatch.setattr(importar, "persist_records", Mock(side_effect=error))
    assert importar.main([str(path), "--target", "test"]) == 1
    output = capsys.readouterr()
    assert not output.out and output.err
    assert "segredo-sintetico" not in output.err and "Traceback" not in output.err
    if stage == "save":
        engine.return_value.dispose.assert_called_once_with()
