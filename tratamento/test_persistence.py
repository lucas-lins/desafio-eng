from uuid import uuid4

import pytest
from sqlalchemy import insert, select, text
from sqlalchemy.exc import IntegrityError

from backend.app_database import app_engine, read_app_settings
from backend.models import Area, Demand, Project
from tratamento.persistence import persist_records


def test_empty_import():
    assert persist_records(None, []) == 0


@pytest.fixture
def connection():
    cfg = read_app_settings("test")
    engine = app_engine("test")
    try:
        with engine.connect() as conn:
            tx = conn.begin()
            try:
                identity = conn.execute(text("SELECT current_database(), current_user")).one()
                if tuple(identity) != (cfg.database, "desafio_app_test"):
                    pytest.fail("Banco ou usuário de testes inesperado")
                yield conn
            finally:
                tx.rollback()
    finally:
        engine.dispose()


def record():
    tag = uuid4().hex
    return dict(source_item=str(uuid4().int), project_name=f"Projeto {tag}",
                area_name=f"Área {tag}", status="Planejamento",
                exclusive=False, source_priority=0)


def test_save_with_and_without_area(connection):
    first = record()
    other = dict(record(), project_name=first["project_name"], area_name=None)
    assert persist_records(connection, [first, other]) == 2
    query = (select(Demand.source_item, Project.name, Area.name, Demand.exclusive,
                    Demand.source_priority)
             .select_from(Demand).join(Project).outerjoin(Area)
             .where(Demand.source_item.in_([first["source_item"], other["source_item"]])))
    assert set(connection.execute(query)) == {
        (row["source_item"], row["project_name"], row["area_name"], False, 0)
        for row in (first, other)
    }


def test_repeat_keeps_original_row(connection):
    row = record()
    query = select(Demand.__table__).where(Demand.source_item == row["source_item"])
    assert persist_records(connection, [row]) == 1
    before = connection.execute(query).one()
    assert persist_records(connection, [row]) == 0
    assert connection.execute(query).one() == before


def test_mixed_batch_preserves_existing_and_manual_demands(connection):
    row = record()
    project = connection.scalar(insert(Project).values(name=row["project_name"])
                                .returning(Project.id))
    for item in (row["source_item"], None):
        connection.execute(insert(Demand).values(
            project_id=project, source_item=item, status="Concluído", notes="Edição local"
        ))
    query = select(Demand.__table__).where(Demand.project_id == project).order_by(Demand.id)
    before = connection.execute(query).all()
    fresh = record()
    assert persist_records(connection, [row, fresh]) == 1
    assert connection.execute(query).all() == before
    assert connection.scalar(select(Demand.id).where(
        Demand.source_item == fresh["source_item"])) is not None
    assert connection.scalar(select(Area.id).where(Area.name == row["area_name"])) is None


def test_failure_rolls_back_entire_batch(connection):
    first = record()
    invalid = dict(record(), estimated_days=-1)
    with pytest.raises(IntegrityError) as error:
        persist_records(connection, [first, invalid])
    assert error.value.orig.diag.constraint_name == "ck_days"
    for row in (first, invalid):
        for column, key in ((Demand.source_item, "source_item"),
                            (Project.name, "project_name"), (Area.name, "area_name")):
            assert connection.scalar(select(column).where(column == row[key])) is None
