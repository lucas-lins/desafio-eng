from datetime import date
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import inspect, text

from backend.models import Area, Demand, Project
from backend.tests.test_schema import migrated as migrated, session as session


COLUMNS = {
    "vw_carteira_area": "area_id area status total esforco_elevado dedicacao_exclusiva sem_data_final",
    "vw_concentracao_projeto": (
        "project_id projeto total ativas suspensas areas_identificadas participacao_pct posicao_ativas"
    ),
    "vw_qualidade_cadastro": (
        "status total sem_data_final concluidas_abaixo_100 concluidas_sem_progresso datas_invertidas revisar"
    ),
    "vw_criticidade_demandas": (
        "demanda_id project_id area_id status impact urgency effort exclusive progress_pct "
        "sem_data_final pontos criticidade"
    ),
}


def test_empty_views_and_columns(session):
    for view, columns in COLUMNS.items():
        result = session.execute(text(f"SELECT * FROM {view}"))
        assert set(result.keys()) == set(columns.split())
        assert result.all() == []


def test_area_and_status(session):
    project = Project(name="Projeto A")
    area = Area(name="TI")
    session.add_all([
        Demand(project=project, area=area, status="Planejamento", effort="Alto", exclusive=True),
        Demand(project=project, area=area, status="Planejamento", effort="Muito Alto",
               exclusive=False, end_date=date(2025, 4, 1)),
        Demand(project=project, area=area, status="Suspenso", effort="Baixo"),
        Demand(project=project, status="Planejamento"),
    ])
    session.flush()
    assert set(session.execute(text("""
        SELECT area_id, area, status, total, esforco_elevado, dedicacao_exclusiva, sem_data_final
        FROM vw_carteira_area
    """))) == {
        (area.id, "TI", "Planejamento", 2, 2, 1, 1),
        (area.id, "TI", "Suspenso", 1, 0, 0, 1),
        (None, "Sem área", "Planejamento", 1, 0, 0, 1),
    }


def test_project_ranking(session):
    a, b, c = [Project(name=name) for name in "ABC"]
    ti, infra = Area(name="TI"), Area(name="Infraestrutura")
    session.add_all([
        Demand(project=a, area=ti, status="Planejamento"),
        Demand(project=a, area=ti, status="Suspenso"),
        Demand(project=b, status="Em Andamento"),
        Demand(project=c, area=ti, status="Cancelado"),
        Demand(project=c, area=infra, status="Concluído"),
        Demand(project=c, area=ti, status="Concluído"),
        Project(name="Sem demandas"),
    ])
    session.flush()
    assert session.execute(text("""
        SELECT projeto, total, ativas, suspensas, areas_identificadas,
               participacao_pct, posicao_ativas
        FROM vw_concentracao_projeto ORDER BY projeto
    """)).all() == [
        ("A", 2, 1, 1, 1, Decimal("33.33"), 1),
        ("B", 1, 1, 0, 0, Decimal("16.67"), 1),
        ("C", 3, 0, 0, 2, Decimal("50.00"), 2),
    ]


def test_quality_counts_each_demand_once(session):
    project = Project(name="Projeto A")
    end = date(2025, 1, 10)
    session.add_all([
        Demand(project=project, status="Concluído", progress_pct=99),
        Demand(project=project, status="Concluído", end_date=end, progress_pct=None),
        Demand(project=project, status="Concluído", end_date=end, progress_pct=100),
        Demand(project=project, status="Planejamento", start_date=date(2025, 1, 11), end_date=end),
        Demand(project=project, status="Planejamento", start_date=end, end_date=end),
    ])
    session.flush()
    assert set(session.execute(text("""
        SELECT status, total, sem_data_final, concluidas_abaixo_100,
               concluidas_sem_progresso, datas_invertidas, revisar
        FROM vw_qualidade_cadastro
    """))) == {
        ("Concluído", 3, 1, 1, 1, 0, 2),
        ("Planejamento", 2, 0, 0, 0, 1, 1),
    }


@pytest.mark.parametrize("impact,expected", [
    ("Baixo", [(2, "Baixa"), (3, "Baixa"), (4, "Média"), (5, "Alta")]),
    ("Médio", [(3, "Baixa"), (4, "Média"), (5, "Alta"), (6, "Alta")]),
    ("Alto", [(4, "Média"), (5, "Alta"), (6, "Alta"), (7, "Crítica")]),
    ("Crítico", [(5, "Alta"), (6, "Alta"), (7, "Crítica"), (8, "Crítica")]),
])
def test_criticality_matrix(session, impact, expected):
    project = Project(name="Projeto A")
    levels = ["Baixa", "Média", "Alta", "Crítica"]
    for urgency in levels:
        session.add(Demand(project=project, status="Em Andamento", impact=impact, urgency=urgency))
    session.flush()
    rows = session.execute(text("SELECT urgency, pontos, criticidade FROM vw_criticidade_demandas"))
    assert set(rows) == {(u, p, c) for u, (p, c) in zip(levels, expected, strict=True)}


@pytest.mark.parametrize("impact,urgency", [(None, "Alta"), ("Alto", None), (None, None)])
def test_missing_inputs(session, impact, urgency):
    session.add(Demand(project=Project(name="Projeto A"), status="Planejamento",
                       impact=impact, urgency=urgency, source_priority=99))
    session.flush()
    assert session.execute(text("""
        SELECT pontos, criticidade, sem_data_final FROM vw_criticidade_demandas
    """)).one() == (None, "Não classificada", True)


def test_status_changes_are_visible(session):
    row = Demand(project=Project(name="Projeto A"), status="Planejamento",
                 impact="Crítico", urgency="Alta", end_date=date(2025, 1, 1))
    session.add(row)
    query = text("SELECT demanda_id, sem_data_final FROM vw_criticidade_demandas")
    for status in ("Planejamento", "Suspenso", "Em Andamento", "Concluído", "Cancelado"):
        row.status = status
        session.flush()
        expected = [(row.id, False)] if status in ("Planejamento", "Em Andamento") else []
        assert session.execute(query).all() == expected


def test_views_downgrade_and_upgrade(migrated):
    conn, cfg = migrated
    schema = conn.scalar(text("SELECT current_schema()"))
    assert schema.startswith("test_")
    savepoint = conn.begin_nested()
    try:
        project = conn.scalar(text("INSERT INTO projects(name) VALUES ('Projeto A') RETURNING id"))
        conn.execute(text("INSERT INTO demands(project_id, status) VALUES (:p, 'Planejamento')"),
                     {"p": project})
        command.downgrade(cfg, "6f88bc63788b")
        assert set(inspect(conn).get_view_names(schema=schema)).isdisjoint(COLUMNS)
        assert conn.scalar(text("SELECT count(*) FROM demands")) == 1
        command.upgrade(cfg, "a04c8b71f293")
        assert set(COLUMNS) <= set(inspect(conn).get_view_names(schema=schema))
        assert conn.scalar(text("SELECT total FROM vw_concentracao_projeto")) == 1
    finally:
        savepoint.rollback()
