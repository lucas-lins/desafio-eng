from datetime import date
from decimal import Decimal
import pytest

from tratamento import transform as tr
from tratamento.extract import HEADERS, RawRow

def test_dates():
    assert tr.parse_date("09/10/2025") == date(2025, 10, 9)
    assert tr.parse_end_date("SEM DATA FINAL CADASTRADA") is None
    assert tr.parse_end_date(" ") is None
    with pytest.raises(ValueError):
        tr.parse_date("31/02/2025")


def test_days():
    assert tr.parse_days("1 dia") == 1
    assert tr.parse_days("10 dias") == 10
    assert tr.parse_days(0) == 0
    with pytest.raises(ValueError):
        tr.parse_days("-3 dias")


def test_progress():
    assert tr.parse_progress("7%") == Decimal("7")
    assert tr.parse_progress("66,7") == Decimal("66.7")
    assert tr.parse_progress("0%") == 0
    assert tr.parse_progress("100%") == 100
    assert tr.parse_progress(None) is None


def test_invalid_progress():
    for value in ("-1%", "101%", "abc"):
        with pytest.raises(ValueError):
            tr.parse_progress(value)

def test_categories():
    assert tr.category(" medio ", tr.IMPACT) == "Médio"
    assert tr.category("MÉDIO", tr.URGENCY) == "Média"
    assert tr.category("critica", tr.URGENCY) == "Crítica"
    assert tr.category("MUITO  ALTO", tr.EFFORT) == "Muito Alto"
    assert tr.category("concluido", tr.STATUS) == "Concluído"


def test_areas():
    for value in ("TI", "ti", "T.I", "T.I.C", "t.i.c"):
        assert tr.category(value, tr.AREA) == "TI"
    assert tr.category("SEGURANÇA", tr.AREA) == "Segurança"


def test_exclusive():
    assert tr.parse_exclusive("SIm") is True
    assert tr.parse_exclusive("NÃO") is False
    assert tr.parse_exclusive("nao") is False
    assert tr.parse_exclusive(" ") is None


def test_unknown_values():
    with pytest.raises(ValueError):
        tr.category("indefinido", tr.IMPACT)
    with pytest.raises(ValueError):
        tr.parse_exclusive("talvez")

@pytest.mark.parametrize(
    "options, masculine, feminine, expected",
    [
        (tr.IMPACT, "baixo", "baixa", "Baixo"),
        (tr.IMPACT, "médio", "média", "Médio"),
        (tr.IMPACT, "alto", "alta", "Alto"),
        (tr.IMPACT, "crítico", "crítica", "Crítico"),
        (tr.URGENCY, "baixo", "baixa", "Baixa"),
        (tr.URGENCY, "médio", "média", "Média"),
        (tr.URGENCY, "alto", "alta", "Alta"),
        (tr.URGENCY, "crítico", "crítica", "Crítica"),
        (tr.EFFORT, "baixo", "baixa", "Baixo"),
        (tr.EFFORT, "médio", "média", "Médio"),
        (tr.EFFORT, "alto", "alta", "Alto"),
        (tr.EFFORT, "muito alto", "muito alta", "Muito Alto"),
    ],
)
def test_category_gender(options, masculine, feminine, expected):
    assert tr.category(masculine, options) == expected
    assert tr.category(feminine, options) == expected

def sample_row():
    values = dict.fromkeys(HEADERS)
    values.update({
        "ITEM": 101,
        "PROJETO": " Projeto Alfa ",
        "STATUS": "Concluído",
        "Prioridade": 0,
        "Exige dedicação exclusiva?": "nao",
        "DATA: INÍCIO": "09/10/2025",
        "DATA: FIM": "SEM DATA FINAL CADASTRADA",
        "PROGRESSO %": "66,7",
        "OBSERVAÇÃO": "   ",
    })
    return RawRow(line=8, values=values)


def test_transform_row():
    row = sample_row()
    result = tr.transform_row(row)
    assert len(result) == 17
    assert result["source_item"] == "101"
    assert result["project_name"] == "Projeto Alfa"
    assert result["source_priority"] == 0
    assert result["exclusive"] is False
    assert result["start_date"] == date(2025, 10, 9)
    assert result["end_date"] is None
    assert result["notes"] is None
    #decidi manter status concluído mesmo com a inconsistencia de progresso abaixo de 100%
    assert result["status"] == "Concluído"
    assert result["progress_pct"] == Decimal("66.7")
    assert row.values["PROGRESSO %"] == "66,7"


def test_item():
    assert tr.parse_item("001") == "001"
    assert tr.parse_item(101.0) == "101"
    with pytest.raises(ValueError):
        tr.parse_item(1.5)


def test_required_fields():
    for header in ("ITEM", "PROJETO", "STATUS"):
        row = sample_row()
        row.values[header] = " "
        with pytest.raises(ValueError, match=f"Linha 8, {header}: campo obrigatório"):
            tr.transform_row(row)


def test_error_location():
    row = sample_row()
    row.values["DATA: INÍCIO"] = "31/02/2025"
    with pytest.raises(ValueError, match="Linha 8, DATA: INÍCIO"):
        tr.transform_row(row)