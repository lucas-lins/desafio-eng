from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt


Status = Literal["Planejamento", "Em Andamento", "Suspenso", "Concluído", "Cancelado"]
Impact = Literal["Baixo", "Médio", "Alto", "Crítico"]
Urgency = Literal["Baixa", "Média", "Alta", "Crítica"]
Effort = Literal["Baixo", "Médio", "Alto", "Muito Alto"]


class DemandFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int = Field(default=1, ge=1, le=2147483647)
    page_size: int = Field(default=10, ge=1, le=100)
    status: Status | None = None
    project_id: PositiveInt | None = Field(default=None, le=2147483647)
    area_id: PositiveInt | None = Field(default=None, le=2147483647)
    impact: Impact | None = None
    urgency: Urgency | None = None
    effort: Effort | None = None
    exclusive: bool | None = None
    source_item: str | None = Field(default=None, pattern=r"^[0-9]+$")


class Reference(BaseModel):
    id: int
    name: str


class DemandSummary(BaseModel):
    id: int
    source_item: str | None
    project_id: int
    project_name: str
    area_id: int | None
    area_name: str | None
    status: Status
    impact: Impact | None
    urgency: Urgency | None
    effort: Effort | None
    exclusive: bool | None
    start_date: date | None
    end_date: date | None
    progress_pct: float | None


class DemandDetail(DemandSummary):
    source_priority: int | None
    estimated_days: int | None
    created_at: datetime
    updated_at: datetime


class AdminDetail(DemandDetail):
    objective: str | None
    notes: str | None
    requester: str | None
    assignee: str | None


class DemandPage(BaseModel):
    items: list[DemandSummary]
    total: int
    page: int
    page_size: int
