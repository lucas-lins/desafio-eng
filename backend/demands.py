from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.access import protected_router, require_access
from backend.api_database import get_session
from backend.demand_schemas import (
    AdminDetail, DemandDetail, DemandFilters, DemandPage, Reference,
)
from backend.models import Area, Demand, Project
from backend.sessions import SessionUser


demands = protected_router("/demandas", "Demandas")
projects = protected_router("/projetos", "Projetos")
areas = protected_router("/areas", "Áreas")
Database = Annotated[Session, Depends(get_session)]


def summary_query():
    return (select(
        Demand.id, Demand.source_item, Demand.project_id, Project.name.label("project_name"),
        Demand.area_id, Area.name.label("area_name"), Demand.status, Demand.impact,
        Demand.urgency, Demand.effort, Demand.exclusive, Demand.start_date,
        Demand.end_date, Demand.progress_pct,
    ).select_from(Demand).join(Project).outerjoin(Area))


@demands.get("")
def list_demands(filters: Annotated[DemandFilters, Query()], db: Database,
                 response: Response) -> DemandPage:
    response.headers["Cache-Control"] = "no-store"
    conditions = []
    for column in (Demand.status, Demand.project_id, Demand.area_id, Demand.impact,
                   Demand.urgency, Demand.effort, Demand.exclusive, Demand.source_item):
        value = getattr(filters, column.key)
        if value is not None:
            conditions.append(column == value)

    total = db.scalar(select(func.count()).select_from(Demand).where(*conditions))
    query = (summary_query().where(*conditions)
             .order_by(Demand.created_at.desc(), Demand.id.desc())
             .offset((filters.page - 1) * filters.page_size).limit(filters.page_size))
    return DemandPage(items=db.execute(query).mappings().all(), total=total,
                      page=filters.page, page_size=filters.page_size)


@demands.get("/{id}")
def get_demand(id: Annotated[int, Path(ge=1, le=2147483647)], db: Database,
               user: Annotated[SessionUser, Depends(require_access)],
               response: Response) -> AdminDetail | DemandDetail:
    response.headers["Cache-Control"] = "no-store"
    query = summary_query().add_columns(
        Demand.source_priority, Demand.estimated_days, Demand.created_at, Demand.updated_at
    )
    if user.role == "admin":
        query = query.add_columns(Demand.objective, Demand.notes, Demand.requester, Demand.assignee)
    row = db.execute(query.where(Demand.id == id)).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Demanda não encontrada.")
    schema = AdminDetail if user.role == "admin" else DemandDetail
    return schema.model_validate(row)


def references(db, model):
    query = select(model.id, model.name).order_by(func.lower(model.name), model.id)
    return [Reference(id=row.id, name=row.name) for row in db.execute(query)]


@projects.get("")
def list_projects(db: Database) -> list[Reference]:
    return references(db, Project)


@areas.get("")
def list_areas(db: Database) -> list[Reference]:
    return references(db, Area)
