"""Indicadores da carteira inteira, independentes da paginação do CRUD."""
from typing import Annotated

from fastapi import Depends, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.access import protected_router
from backend.api_database import get_session


router = protected_router("/insights", "Insights")


class AreaSummary(BaseModel):
    area: str
    total: int
    esforco_elevado: int
    dedicacao_exclusiva: int


class ProjectSummary(BaseModel):
    projeto: str
    total: int
    ativas: int
    participacao_pct: float


class Quality(BaseModel):
    total: int
    revisar: int
    sem_data_final: int
    concluidas_abaixo_100: int
    concluidas_sem_progresso: int
    datas_invertidas: int


class Severity(BaseModel):
    criticidade: str
    total: int


class Insights(BaseModel):
    areas: list[AreaSummary]
    projetos: list[ProjectSummary]
    qualidade: Quality
    criticidade: list[Severity]


# Uma única consulta mantém os quatro recortes na mesma fotografia do banco.
# A view de qualidade já conta cada demanda a revisar apenas uma vez.
SUMMARY = text("""
    WITH areas AS (
        SELECT area_id, area, sum(total) AS total,
               sum(esforco_elevado) AS esforco_elevado,
               sum(dedicacao_exclusiva) AS dedicacao_exclusiva
        FROM vw_carteira_area GROUP BY area_id, area
    ), projetos AS (
        SELECT projeto, total, ativas, participacao_pct
        FROM vw_concentracao_projeto
        ORDER BY posicao_ativas, total DESC, projeto, project_id LIMIT 5
    ), qualidade AS (
        SELECT coalesce(sum(total), 0) AS total,
               coalesce(sum(revisar), 0) AS revisar,
               coalesce(sum(sem_data_final), 0) AS sem_data_final,
               coalesce(sum(concluidas_abaixo_100), 0) AS concluidas_abaixo_100,
               coalesce(sum(concluidas_sem_progresso), 0) AS concluidas_sem_progresso,
               coalesce(sum(datas_invertidas), 0) AS datas_invertidas
        FROM vw_qualidade_cadastro
    ), niveis AS (
        SELECT criticidade, count(*) AS total
        FROM vw_criticidade_demandas GROUP BY criticidade
    )
    SELECT coalesce((SELECT json_agg(a ORDER BY total DESC, area, area_id)
                     FROM areas a), '[]'::json) AS areas,
           coalesce((SELECT json_agg(p ORDER BY ativas DESC, total DESC, projeto)
                     FROM projetos p), '[]'::json) AS projetos,
           (SELECT row_to_json(q) FROM qualidade q) AS qualidade,
           coalesce((SELECT json_agg(n ORDER BY criticidade)
                     FROM niveis n), '[]'::json) AS criticidade
""")


@router.get("")
def insights(response: Response, db: Annotated[Session, Depends(get_session)]) -> Insights:
    response.headers["Cache-Control"] = "no-store"
    return Insights.model_validate(db.execute(SUMMARY).mappings().one())
