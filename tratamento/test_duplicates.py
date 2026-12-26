import pytest
from tratamento.extract import RawRow
from tratamento.duplicates import handle_duplicates

def make_row(line=2, **changes):
    values = {
        "ITEM": 1,
        "Impacto": "Alto",
        "Urgência": "Média",
        "Esforço": "Baixo",
        "Prioridade": 0,
        "PROJETO": "Projeto A",
        "STATUS": "Em Andamento",
        "Exige dedicação exclusiva?": "Sim",
        "Prazo estimado": "10 dias",
        "OBJETIVO": "Melhorar o sistema",
        "Área": "TI",
        "SOLICITANTE": "Solicitante A",
        "DATA: INÍCIO": "10/01/2025",
        "DATA: FIM": "20/01/2025",
        "PROGRESSO %": "50%",
        "OBSERVAÇÃO": None,
        "RESPONSÁVEL": "Responsável A",
    }

    values.update(changes)
    return RawRow(line=line, values=values)

def test_distinct_items():
    rows = [
        make_row(line=2, ITEM=1),
        make_row(line=3, ITEM=2),
    ]

    result = handle_duplicates(rows)

    assert len(result) == 2
    assert result[0]["source_item"] == "1"
    assert result[1]["source_item"] == "2"


def test_identical_duplicates():
    rows = [
        make_row(line=2),
        make_row(line=3),
        make_row(line=4),
    ]

    result = handle_duplicates(rows)

    assert len(result) == 1
    assert result[0]["source_item"] == "1"


def test_normalized_duplicates():
    rows = [
        make_row(line=2),
        make_row(
            line=3,
            **{
                "Urgência": "MÉDIO",
                "Área": "t.i.c",
                "Exige dedicação exclusiva?": "SIM",
                "PROGRESSO %": "50,0",
            },
        ),
    ]

    result = handle_duplicates(rows)

    assert len(result) == 1


def test_conflicting_duplicates():
    rows = [
        make_row(line=2),
        make_row(line=5, STATUS="Concluído"),
    ]

    with pytest.raises(
        ValueError,
        match=r"ITEM 1.*linhas 2 e 5",
    ):
        handle_duplicates(rows)


def test_empty_rows():
    assert handle_duplicates([]) == []
