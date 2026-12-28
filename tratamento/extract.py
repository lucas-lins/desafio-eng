from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from unicodedata import combining, normalize
from openpyxl import load_workbook

HEADERS = (
    "ITEM", "Impacto", "Urgência", "Esforço", "Prioridade", "PROJETO", "STATUS",
    "Exige dedicação exclusiva?", "Prazo estimado", "OBJETIVO", "Área", "SOLICITANTE",
    "DATA: INÍCIO", "DATA: FIM", "PROGRESSO %", "OBSERVAÇÃO", "RESPONSÁVEL",
)


class ExtractionError(ValueError):
    """O arquivo não pode ser processado com o contrato esperado."""


@dataclass
class RawRow:
    line: int
    values: dict[str, object]


def header_key(value: object) -> str:
    # Aqui eu removo os espaços extras, caixa e acentos para comparar os cabeçalhos
    text = " ".join(str(value).split()).casefold()
    return "".join(c for c in normalize("NFD", text) if not combining(c))


def column_map(header: tuple) -> dict[str, int]:
    expected = {header_key(name): name for name in HEADERS}
    positions = {}
    for index, cell in enumerate(header):
        if cell.value is None:
            continue
        key = header_key(cell.value)
        if key in expected:
            positions[expected[key]] = index

    missing = [name for name in HEADERS if name not in positions]
    if missing:
        raise ExtractionError("Colunas ausentes: " + ", ".join(missing))
    return positions


def read_rows(path: str | Path | BytesIO) -> list[RawRow]:
    workbook = load_workbook(path, read_only=True, data_only=False)
    try:
        if "Projetos" not in workbook.sheetnames:
            raise ExtractionError("Aba Projetos ausente")

        sheet = workbook["Projetos"]
        rows = sheet.iter_rows()
        positions = column_map(next(rows, ()))
        result = []

        # Começa em 2 pq a linha 1 é cabeçalho
        for line, cells in enumerate(rows, start=2):
            values = {name: cells[i].value for name, i in positions.items()}
            if all(v is None or str(v).strip() == "" for v in values.values()):
                continue
            result.append(RawRow(line, values))

        return result
    finally:
        workbook.close()