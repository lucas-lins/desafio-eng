from pathlib import Path

from tratamento.duplicates import handle_duplicates
from tratamento.extract import read_rows


def prepare_records(path: str | Path) -> list[dict[str, object]]:
    rows = read_rows(path)
    return handle_duplicates(rows)
