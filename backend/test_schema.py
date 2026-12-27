"""Testes de integração da estrutura de demandas no PostgreSQL de testes."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from backend.database import check_target, migration_engine
from backend.models import Area, Demand, Project


@pytest.fixture(scope="module")
def migrated():
    engine = migration_engine("test")
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            check_target(conn, "test")
            schema = "test_" + uuid4().hex
            conn.execute(CreateSchema(schema))
            conn.execute(text("SELECT set_config('search_path', :name, true)"), {"name": schema})
            if conn.scalar(text("SELECT current_schema()")) != schema:
                pytest.fail("Não foi possível isolar o esquema de testes.")

            cfg = Config("alembic.ini")
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
            yield conn, cfg
        finally:
            if tx.is_active:
                tx.rollback()


@pytest.fixture
def session(migrated):
    conn, _ = migrated
    with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
        yield db


@pytest.fixture
def refs(session):
    project = Project(name="Gestão de Contratos")
    area = Area(name="TI")
    session.add_all([project, area])
    session.flush()
    return project, area


def demand(refs, **changes):
    project, area = refs
    data = dict(project_id=project.id, area_id=area.id, status="Concluído",
                source_item="001", progress_pct=Decimal("66.7"),
                source_priority=0, exclusive=False, estimated_days=0)
    return Demand(**{**data, **changes})


def rejected(session, code, constraint=None):
    with pytest.raises(IntegrityError) as error:
        session.flush()
    assert error.value.orig.sqlstate == code
    if constraint:
        assert error.value.orig.diag.constraint_name == constraint


def test_repeat_upgrade(migrated):
    conn, cfg = migrated
    head = ScriptDirectory.from_config(cfg).get_current_head()
    assert head and MigrationContext.configure(conn).get_current_revision() == head
    savepoint = conn.begin_nested()
    try:
        key = conn.scalar(Project.__table__.insert().values(name="Projeto de teste").returning(Project.id))
        command.upgrade(cfg, "head")
        assert MigrationContext.configure(conn).get_current_revision() == head
        assert conn.scalar(select(Project.name).where(Project.id == key)) == "Projeto de teste"
    finally:
        savepoint.rollback()


def test_roundtrip(session, refs):
    # A origem pode informar uma demanda concluída abaixo de 100%.
    row = demand(refs, area_id=None)
    session.add(row)
    session.flush()
    session.refresh(row)
    assert row.id is not None and row.source_item == "001"
    assert row.project.id == refs[0].id and row.area is None
    assert row.end_date is None and row.progress_pct == Decimal("66.7")
    assert row.source_priority == row.estimated_days == 0
    assert row.exclusive is False
    assert row.created_at.tzinfo and row.updated_at.tzinfo


def test_multiple_demands(session, refs):
    rows = [demand(refs, source_item=item, progress_pct=pct)
            for item, pct in [("001", 0), ("1", 100), (None, None), (None, 50)]]
    session.add_all(rows)
    session.flush()
    assert len({row.id for row in rows}) == 4
    assert session.scalar(select(func.count()).select_from(Project)) == 1


def test_duplicate_item(session, refs):
    session.add_all([demand(refs), demand(refs)])
    rejected(session, "23505", "uq_demands_source_item")


@pytest.mark.parametrize("model,name,constraint", [
    (Project, "  Gestão   DE contratos ", "uq_projects_name_normalized"),
    (Area, "TI", "uq_areas_name"),
])
def test_duplicate_name(session, refs, model, name, constraint):
    session.add(model(name=name))
    rejected(session, "23505", constraint)


def test_accents_preserved(session, refs):
    session.add(Project(name="Gestao de Contratos"))
    session.flush()
    assert session.scalar(select(func.count()).select_from(Project)) == 2


@pytest.mark.parametrize("model", [Area, Project])
def test_blank_name(session, model):
    session.add(model(name="   "))
    rejected(session, "23514", f"ck_{model.__tablename__}_name")


@pytest.mark.parametrize("field,value,code,constraint", [
    ("project_id", None, "23502", None),
    ("status", None, "23502", None),
    ("project_id", -1, "23503", "fk_demands_project"),
    ("area_id", -1, "23503", "fk_demands_area"),
    ("source_item", "  ", "23514", "ck_demands_source_item"),
    ("status", "Inválido", "23514", "ck_status"),
    ("impact", "Muito Alto", "23514", "ck_impact"),
    ("urgency", "Alto", "23514", "ck_urgency"),
    ("effort", "Crítico", "23514", "ck_effort"),
    ("estimated_days", -1, "23514", "ck_days"),
    ("progress_pct", -1, "23514", "ck_progress"),
    ("progress_pct", 101, "23514", "ck_progress"),
])
def test_invalid_demand(session, refs, field, value, code, constraint):
    session.add(demand(refs, **{field: value}))
    rejected(session, code, constraint)


@pytest.mark.parametrize("index,constraint", [(0, "fk_demands_project"), (1, "fk_demands_area")])
def test_referenced_row(session, refs, index, constraint):
    session.add(demand(refs))
    session.flush()
    session.delete(refs[index])
    rejected(session, "23503", constraint)


def test_delete_demand(session, refs):
    row = demand(refs)
    session.add(row)
    session.flush()
    session.delete(row)
    session.flush()
    for model in (Project, Area):
        assert session.scalar(select(func.count()).select_from(model)) == 1


def test_audit_update(session, refs):
    previous = datetime(2000, 1, 1, tzinfo=timezone.utc)
    row = demand(refs, created_at=previous, updated_at=previous)
    session.add(row)
    session.flush()
    row.notes = "Revisão"
    session.flush()
    session.refresh(row)
    assert row.created_at == previous and row.updated_at > previous
