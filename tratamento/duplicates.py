from tratamento.extract import RawRow
from tratamento.transform import transform_row

def handle_duplicates(rows: list[RawRow]) -> list[dict[str, object]]:
    records = {}
    lines = {}

    for row in rows:
        record = transform_row(row)
        item = record["source_item"]

        # vou usar ITEM como identificador unico
        if item not in records:
            records[item] = record
            lines[item] = row.line
            continue

        # registros equivalentes após a normalização não precisam ser armazenados mais de uma vez
        if records[item] == record:
            continue
        raise ValueError(
            f"Conflito de duplicidade: ITEM {item} possui "
            f"informações diferentes nas linhas "
            f"{lines[item]} e {row.line}"
        )
    return list(records.values())