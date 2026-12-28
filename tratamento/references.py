from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.models import Area, Demand, Project, project_key


def _reference_id(session, model, name):
    match = (project_key(Project.name) == project_key(name)
             if model is Project else Area.name == name)
    query = select(model.id).where(match)
    existing = session.scalar(query)
    if existing is not None:
        return existing

    statement = insert(model).values(name=name).on_conflict_do_nothing().returning(model.id)
    created = session.scalar(statement)
    if created is not None:
        return created
    return session.execute(query).scalar_one()


def resolve_references(session: Session, records: list[dict]) -> list[dict]:
    """Recebe o lote já validado e devolve apenas as demandas novas, com suas FKs."""
    if not records:
        return []

    items = [record["source_item"] for record in records]
    existing = set(session.scalars(
        select(Demand.source_item).where(Demand.source_item.in_(items))
    ))
    projects = {}
    areas = {}
    pending = []
    for record in records:
        if record["source_item"] in existing:
            continue

        values = record.copy()
        project = values.pop("project_name")
        area = values.pop("area_name")
        if project not in projects:
            projects[project] = _reference_id(session, Project, project)
        if area is not None and area not in areas:
            areas[area] = _reference_id(session, Area, area)
        values["project_id"] = projects[project]
        values["area_id"] = areas.get(area)
        pending.append(values)

    return pending
