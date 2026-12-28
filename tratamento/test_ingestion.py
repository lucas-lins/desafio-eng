from uuid import uuid4

import pytest
from sqlalchemy import select

from backend.models import Area, Demand, Project
from tratamento import importar
from tratamento.test_extract import FIRST, HEADERS, SECOND, make_excel
from tratamento.test_persistence import connection as connection


def snapshot(conn):
    return tuple(
        conn.execute(select(model.__table__).order_by(model.id)).all()
        for model in (Demand, Project, Area)
    )


@pytest.fixture
def run_import(connection, monkeypatch):
    save = importar.persist_records

    def save_in_test(engine, records):
        return save(connection, records)

    monkeypatch.setattr(importar, "persist_records", save_in_test)

    def run(path):
        return importar.main([str(path), "--target", "test"])

    return run


def example():
    first, second = FIRST.copy(), SECOND.copy()
    tag = str(uuid4().int)
    first[0], second[0] = "00" + tag, tag
    first[5] = second[5] = f"Projeto {tag}"
    return first, second


def test_repeat_excel(connection, tmp_path, run_import, capsys):
    first, second = example()
    path = make_excel(tmp_path, HEADERS, [first, second, first])
    assert run_import(path) == 0
    assert "Inseridas: 2 | Já existentes: 0" in capsys.readouterr().out
    query = (select(Demand.source_item, Project.name, Area.name)
             .select_from(Demand).join(Project).join(Area)
             .where(Demand.source_item.in_([first[0], second[0]])))
    assert set(connection.execute(query)) == {(r[0], r[5], "TI") for r in (first, second)}
    before = snapshot(connection)
    assert run_import(path) == 0
    assert "Inseridas: 0 | Já existentes: 2" in capsys.readouterr().out
    if snapshot(connection) != before:
        pytest.fail("A segunda carga alterou os dados armazenados")


def test_reimport_preserves_local_changes(connection, tmp_path, run_import):
    first, _ = example()
    path = make_excel(tmp_path, HEADERS, [first])
    [original] = importar.prepare_records(path)
    edited = dict(original, status="Concluído", notes="Revisão local",
                  project_name=original["project_name"] + " revisado", area_name=None)
    assert importar.persist_records(connection, [edited]) == 1
    before = snapshot(connection)
    assert run_import(path) == 0
    if snapshot(connection) != before:
        pytest.fail("A carga alterou uma edição ou criou referências sem demanda")


def test_invalid_batch_leaves_no_rows(connection, tmp_path, run_import, capsys):
    first, second = example()
    second[HEADERS.index("Prazo estimado")] = "2147483648 dias"
    path = make_excel(tmp_path, HEADERS, [first, second])
    assert importar.prepare_records(path)[1]["estimated_days"] == 2147483648
    before = snapshot(connection)
    assert run_import(path) == 1
    output = capsys.readouterr()
    assert "confirmar a carga" in output.err and not output.out
    assert first[5] not in output.err and "Traceback" not in output.err
    if snapshot(connection) != before:
        pytest.fail("O lote inválido deixou registros no banco")
