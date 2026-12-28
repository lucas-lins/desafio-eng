from datetime import date
from decimal import Decimal

import pytest

from tratamento.extract import ExtractionError
from tratamento.importar import prepare_records
from tratamento.test_extract import FIRST, HEADERS, SECOND, make_excel


def test_prepare_records(tmp_path):
    copy = FIRST.copy()
    copy[HEADERS.index("Área")] = "T.I.C"
    copy[HEADERS.index("PROGRESSO %")] = "7,0"
    path = make_excel(tmp_path, HEADERS, [FIRST, SECOND, copy])

    first, second = prepare_records(path)

    assert [first["source_item"], second["source_item"]] == ["101", "102"]
    assert first["project_name"] == second["project_name"] == "Projeto Alfa"
    assert first["area_name"] == "TI"
    assert first["exclusive"] is False and first["source_priority"] == 0
    assert first["estimated_days"] == 10
    assert first["start_date"] == date(2026, 2, 1)
    assert first["end_date"] is None
    assert second["end_date"] == date(2026, 2, 28)
    assert second["progress_pct"] == Decimal("66.7")


def test_conflict_after_blank_line(tmp_path):
    conflict = FIRST.copy()
    conflict[HEADERS.index("PROGRESSO %")] = "8%"
    path = make_excel(tmp_path, HEADERS, [FIRST, SECOND, [None], conflict])

    with pytest.raises(ValueError, match="ITEM 101.*linhas 2 e 5"):
        prepare_records(path)


def test_invalid_last_row(tmp_path):
    invalid = SECOND.copy()
    invalid[HEADERS.index("STATUS")] = None
    path = make_excel(tmp_path, HEADERS, [FIRST, invalid])

    with pytest.raises(ValueError, match="Linha 3, STATUS: campo obrigatório"):
        prepare_records(path)


def test_missing_column(tmp_path):
    path = make_excel(tmp_path, HEADERS[1:], [FIRST[1:]])
    with pytest.raises(ExtractionError, match="Colunas ausentes: ITEM"):
        prepare_records(path)


def test_empty_sheet(tmp_path):
    path = make_excel(tmp_path, HEADERS, [])
    assert prepare_records(str(path)) == []
