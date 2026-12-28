from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.app_database import app_engine, read_app_settings
from backend.models import Area, Demand, Project
from tratamento.references import resolve_references


def test_empty_batch():
    assert resolve_references(None, []) == []


@pytest.fixture
def session():
    cfg = read_app_settings("test")
    engine = app_engine("test")
    try:
        with engine.connect() as conn:
            tx = conn.begin()
            try:
                current = conn.execute(text("SELECT current_database(), current_user")).one()
                if tuple(current) != (cfg.database, "desafio_app_test"):
                    pytest.fail("Banco ou usuário de testes inesperado")
                with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
                    yield db
            finally:
                if tx.is_active:
                    tx.rollback()
    finally:
        engine.dispose()


def record(item, project, area=None):
    return dict(source_item=str(item), project_name=project, area_name=area,
                status="Planejamento", source_priority=0, exclusive=False)


def test_shared_references(session):
    tag = uuid4().hex
    first = record(uuid4().int, f"Projeto {tag}", f"Área {tag}")
    second = dict(first, source_item=str(uuid4().int))
    a, b = resolve_references(session, [first, second])
    assert a["project_id"] == b["project_id"] and a["project_id"] is not None
    assert a["area_id"] == b["area_id"] and a["area_id"] is not None
    assert "project_name" not in a and "area_name" not in a
    assert first["project_name"] == f"Projeto {tag}" and "area_name" in first
    assert a["source_priority"] == 0 and a["exclusive"] is False
    assert session.scalar(select(Demand.id).where(Demand.source_item == a["source_item"])) is None


def test_existing_names(session):
    tag = uuid4().hex
    project = Project(name=f"Gestão de contratos {tag}")
    area = Area(name=f"Área {tag}")
    session.add_all([project, area])
    session.flush()
    [row] = resolve_references(session, [
        record(uuid4().int, f"  Gestão  DE   CONTRATOS {tag} ", area.name)
    ])
    assert row["project_id"] == project.id
    assert row["area_id"] == area.id


def test_distinct_accents_and_missing_area(session):
    tag = uuid4().hex
    before = session.scalar(select(func.count()).select_from(Area))
    a, b = resolve_references(session, [
        record(uuid4().int, f"Gestão {tag}"),
        record(uuid4().int, f"Gestao {tag}"),
    ])
    assert a["project_id"] != b["project_id"]
    assert a["area_id"] is None and b["area_id"] is None
    assert session.scalar(select(func.count()).select_from(Area)) == before


def test_reimport_does_not_create_orphans(session):
    item = str(uuid4().int)
    original = Project(name=f"Original {item}")
    session.add(Demand(project=original, source_item=item, status="Concluído"))
    session.flush()
    changed = record(item, f"Outro {item}", f"Área {item}")
    new = record(uuid4().int, original.name)
    [row] = resolve_references(session, [changed, new])
    assert row["source_item"] == new["source_item"]
    assert row["project_id"] == original.id
    assert session.scalar(select(Project.id).where(Project.name == changed["project_name"])) is None
    assert session.scalar(select(Area.id).where(Area.name == changed["area_name"])) is None


def test_rollback_reverts_references(session):
    tag = uuid4().hex
    with pytest.raises(RuntimeError, match="falha simulada"):
        with session.begin_nested():
            [row] = resolve_references(session, [record(uuid4().int, tag, tag)])
            raise RuntimeError("falha simulada")
    assert session.get(Project, row["project_id"]) is None
    assert session.get(Area, row["area_id"]) is None
