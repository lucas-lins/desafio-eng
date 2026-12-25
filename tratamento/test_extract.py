from openpyxl import Workbook

from tratamento.extract import read_rows

HEADERS = [
    "ITEM", "Impacto", "Urgência", "Esforço", "Prioridade", "PROJETO", "STATUS",
    "Exige dedicação exclusiva?", "Prazo estimado", "OBJETIVO", "Área", "SOLICITANTE",
    "DATA: INÍCIO", "DATA: FIM", "PROGRESSO %", "OBSERVAÇÃO", "RESPONSÁVEL",
]
FIRST = [
    101, "Alto", "Média", "Baixo", 0, "Projeto Alfa", "Em Andamento",
    "Não", "10 dias", "Revisar cadastro", "TI", "Pessoa A", "01/02/2026",
    "SEM DATA FINAL CADASTRADA", "7%", None, "Pessoa B",
]
SECOND = FIRST.copy()
SECOND[0], SECOND[13], SECOND[14] = 102, "28/02/2026", "66,7"


def make_excel(tmp_path, headers, rows, title="Projetos"):
    path = tmp_path / "exemplo.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    workbook.close()
    return path


def test_preserves_values(tmp_path):
    path = make_excel(tmp_path, HEADERS, [FIRST, SECOND])
    rows = read_rows(path)
    assert [r.line for r in rows] == [2, 3]
    assert [r.values["ITEM"] for r in rows] == [101, 102]
    assert [r.values["PROGRESSO %"] for r in rows] == ["7%", "66,7"]
    assert rows[0].values["PROJETO"] == rows[1].values["PROJETO"] == "Projeto Alfa"
    assert rows[0].values["Prioridade"] == 0
    assert rows[0].values["DATA: FIM"] == "SEM DATA FINAL CADASTRADA"


def test_column_order_and_blank_line(tmp_path):
    #testando leitura em ordem diferente e com planilha suja
    headers = HEADERS[::-1]
    headers[headers.index("Área")] = " area "
    path = make_excel(tmp_path, headers, [FIRST[::-1], [None], SECOND[::-1]])
    rows = read_rows(path)
    assert [r.line for r in rows] == [2, 4]
    assert rows[1].values["ITEM"] == 102
    assert rows[0].values["Área"] == "TI"
