from sqlalchemy import insert
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session

from backend.models import Demand
from tratamento.references import resolve_references


def persist_records(bind: Engine | Connection, records: list[dict]) -> int:
    """Grava o lote validado por prepare_records e retorna quantas demandas entraram."""
    if not records:
        return 0

    with Session(bind, join_transaction_mode="create_savepoint") as session:
        with session.begin():
            pending = resolve_references(session, records)
            if pending:
                session.execute(insert(Demand), pending)
    return len(pending)
