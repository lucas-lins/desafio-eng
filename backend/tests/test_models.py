import re

import pytest
from sqlalchemy import CheckConstraint, Integer, Numeric, Text, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from backend.database import Base
from backend.models import Area, Demand, Project
from tratamento.transform import EFFORT, FIELDS, IMPACT, STATUS, URGENCY


def test_import_fields():
    refs = {"project_name": "project_id", "area_name": "area_id"}
    expected = {refs.get(key, key) for key, _ in FIELDS.values()}
    assert len(expected) == 17
    assert set(Demand.__table__.columns.keys()) == expected | {"id", "created_at", "updated_at"}
    assert {"projects", "areas", "demands"} <= set(Base.metadata.tables)


@pytest.mark.parametrize("model", [Project, Area, Demand])
def test_identity_and_audit(model):
    table = model.__table__
    assert list(table.primary_key.columns.keys()) == ["id"]
    assert isinstance(table.c.id.type, Integer)
    assert table.c.id.identity.always
    for col in (table.c.created_at, table.c.updated_at):
        assert col.type.timezone and col.server_default is not None and not col.nullable
    assert table.c.updated_at.onupdate is not None
    assert all(c.name for c in table.constraints)
    assert "INTEGER GENERATED ALWAYS AS IDENTITY" in str(
        CreateTable(table).compile(dialect=postgresql.dialect())
    )


def test_references():
    table = Demand.__table__
    assert {fk.target_fullname for fk in table.foreign_keys} == {"projects.id", "areas.id"}
    assert all(fk.ondelete == "RESTRICT" for fk in table.foreign_keys)
    assert not table.c.project_id.nullable and table.c.area_id.nullable
    assert not table.c.status.nullable
    assert Demand.project.property.mapper.class_ is Project
    assert Demand.area.property.mapper.class_ is Area


def test_names_and_source():
    item = Demand.__table__.c.source_item
    assert item.nullable and isinstance(item.type, Text)
    for model, column in ((Demand, "source_item"), (Area, "name")):
        assert any(isinstance(c, UniqueConstraint) and list(c.columns.keys()) == [column]
                   for c in model.__table__.constraints)
    assert not Area.__table__.c.name.nullable and not Project.__table__.c.name.nullable
    index = next(i for i in Project.__table__.indexes if i.name == "uq_projects_name_normalized")
    sql = str(CreateIndex(index).compile(dialect=postgresql.dialect()))
    assert index.unique and "lower(btrim(regexp_replace(" in sql
    assert "unaccent" not in sql


@pytest.mark.parametrize("field, domain", [
    ("impact", IMPACT), ("urgency", URGENCY), ("effort", EFFORT), ("status", STATUS),
])
def test_domain_matches_transformation(field, domain):
    check = next(c for c in Demand.__table__.constraints if c.name == "ck_" + field)
    assert set(re.findall(r"'([^']+)'", str(check.sqltext))) == set(domain.values())


def test_numbers_and_missing_dates():
    table = Demand.__table__
    assert isinstance(table.c.progress_pct.type, Numeric)
    assert table.c.end_date.nullable
    checks = {c.name: str(c.sqltext) for c in table.constraints if isinstance(c, CheckConstraint)}
    assert checks["ck_progress"] == "progress_pct BETWEEN 0 AND 100"
    assert checks["ck_days"] == "estimated_days >= 0"
