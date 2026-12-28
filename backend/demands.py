from contextlib import contextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.access import protected_router, require_access
from backend.api_database import get_session
from backend.demand_schemas import (
    AdminDetail, DemandCreate, DemandDetail, DemandFilters, DemandPage, DemandPatch, Reference,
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
    for column in (Demand.id, Demand.status, Demand.project_id, Demand.area_id, Demand.impact,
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
    return demand_detail(db, id, admin=user.role == "admin")


def demand_detail(db: Session, id: int, *, admin: bool) -> AdminDetail | DemandDetail:
    query = summary_query().add_columns(
        Demand.source_priority, Demand.estimated_days, Demand.created_at, Demand.updated_at
    )
    if admin:
        query = query.add_columns(Demand.objective, Demand.notes, Demand.requester, Demand.assignee)
    row = db.execute(query.where(Demand.id == id)).mappings().one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Demanda não encontrada.")
    schema = AdminDetail if admin else DemandDetail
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


def validate_dates(start, end):
    if start and end and end < start:
        raise HTTPException(422, "A data final deve ser igual ou posterior à inicial.")


@contextmanager
def write_transaction(db: Session):
    # A autenticação já iniciou a transação desta requisição.
    try:
        yield
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if error.orig.sqlstate == "23503":
            raise HTTPException(422, "Projeto ou área inexistente.") from None
        raise HTTPException(409, "Conflito ao gravar a demanda.") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(503, "Não foi possível confirmar a operação.") from None


@demands.post("", status_code=201)
def create_demand(data: DemandCreate, db: Database, response: Response) -> AdminDetail:
    validate_dates(data.start_date, data.end_date)
    with write_transaction(db):
        # O INSERT omite source_item, reservado à importação.
        statement = Demand.__table__.insert().values(**data.model_dump()).returning(Demand.id)
        key = db.scalar(statement)
        result = demand_detail(db, key, admin=True)
    response.headers["Location"] = f"/demandas/{key}"
    response.headers["Cache-Control"] = "no-store"
    return result


@demands.patch("/{id}")
def update_demand(id: Annotated[int, Path(ge=1, le=2147483647)], data: DemandPatch,
                  db: Database, response: Response) -> AdminDetail:
    # Campos omitidos permanecem iguais. Null explícito limpa campos opcionais.
    changes = data.model_dump(exclude_unset=True)
    with write_transaction(db):
        dates = db.execute(select(Demand.start_date, Demand.end_date)
                           .where(Demand.id == id).with_for_update()).one_or_none()
        if dates is None:
            raise HTTPException(404, "Demanda não encontrada.")
        if "start_date" in changes or "end_date" in changes:
            validate_dates(changes.get("start_date", dates.start_date),
                           changes.get("end_date", dates.end_date))
        db.execute(Demand.__table__.update().where(Demand.id == id).values(**changes))
        result = demand_detail(db, id, admin=True)
    response.headers["Cache-Control"] = "no-store"
    return result


@demands.delete("/{id}", status_code=204)
def delete_demand(id: Annotated[int, Path(ge=1, le=2147483647)], db: Database) -> Response:
    # Se o ITEM continuar na planilha, uma nova importação poderá recriá-lo.
    with write_transaction(db):
        deleted = db.scalar(Demand.__table__.delete().where(Demand.id == id).returning(Demand.id))
        if deleted is None:
            raise HTTPException(404, "Demanda não encontrada.")
    return Response(status_code=204)
