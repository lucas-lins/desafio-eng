from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, StrictBool, field_validator, model_validator


Status = Literal["Planejamento", "Em Andamento", "Suspenso", "Concluído", "Cancelado"]
Impact = Literal["Baixo", "Médio", "Alto", "Crítico"]
Urgency = Literal["Baixa", "Média", "Alta", "Crítica"]
Effort = Literal["Baixo", "Médio", "Alto", "Muito Alto"]


class DemandFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: PositiveInt | None = Field(default=None, le=2147483647)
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


class DemandFields(BaseModel):
    # O ITEM de origem e os campos de auditoria nunca vêm do formulário.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    area_id: int | None = Field(default=None, strict=True, ge=1, le=2147483647)
    impact: Impact | None = None
    urgency: Urgency | None = None
    effort: Effort | None = None
    source_priority: int | None = Field(default=None, strict=True, ge=0, le=2147483647)
    exclusive: StrictBool | None = None
    estimated_days: int | None = Field(default=None, strict=True, ge=0, le=2147483647)
    start_date: date | None = None
    end_date: date | None = None
    progress_pct: float | None = Field(default=None, strict=True, ge=0, le=100)
    objective: str | None = None
    requester: str | None = None
    assignee: str | None = None
    notes: str | None = None

    @field_validator("objective", "requester", "assignee", "notes")
    @classmethod
    def clean_text(cls, value):
        if value and "\x00" in value:
            raise ValueError("Texto inválido")
        return value or None

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def check_date(cls, value):
        if value is not None and (not isinstance(value, str) or len(value) != 10
                                  or value[4] != "-" or value[7] != "-"):
            raise ValueError("Use AAAA-MM-DD")
        return value


class DemandCreate(DemandFields):
    project_id: int = Field(strict=True, ge=1, le=2147483647)
    status: Status


class DemandPatch(DemandFields):
    project_id: int | None = Field(default=None, strict=True, ge=1, le=2147483647)
    status: Status | None = None

    @model_validator(mode="after")
    def check_patch(self):
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo")
        for key in ("project_id", "status"):
            if key in self.model_fields_set and getattr(self, key) is None:
                raise ValueError("Projeto e status são obrigatórios")
        return self
