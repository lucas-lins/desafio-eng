"""Cria quatro views analíticas para gestão das demandas."""
from alembic import op


revision = "a04c8b71f293"
down_revision = "6f88bc63788b"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE VIEW vw_carteira_area AS
        SELECT a.id AS area_id, coalesce(a.name, 'Sem área') AS area, d.status,
               count(*) AS total,
               count(*) FILTER (WHERE d.effort IN ('Alto', 'Muito Alto')) AS esforco_elevado,
               count(*) FILTER (WHERE d.exclusive) AS dedicacao_exclusiva,
               count(*) FILTER (WHERE d.end_date IS NULL) AS sem_data_final
        FROM demands d LEFT JOIN areas a ON a.id = d.area_id
        GROUP BY a.id, a.name, d.status
    """)

    op.execute("""
        CREATE VIEW vw_concentracao_projeto AS
        WITH carteira AS (
            SELECT project_id, count(*) AS total,
                   count(*) FILTER (WHERE status IN ('Planejamento', 'Em Andamento')) AS ativas,
                   count(*) FILTER (WHERE status = 'Suspenso') AS suspensas,
                   count(DISTINCT area_id) AS areas_identificadas
            FROM demands GROUP BY project_id
        )
        SELECT c.project_id, p.name AS projeto, c.total, c.ativas, c.suspensas, c.areas_identificadas,
               round(100.0 * c.total / nullif(sum(c.total) OVER (), 0), 2) AS participacao_pct,
               dense_rank() OVER (ORDER BY c.ativas DESC) AS posicao_ativas
        FROM carteira c JOIN projects p ON p.id = c.project_id
    """)

    op.execute("""
        CREATE VIEW vw_qualidade_cadastro AS
        WITH sinais AS (
            SELECT status, end_date IS NULL AS sem_fim,
                   status = 'Concluído' AND progress_pct < 100 AS incompleta,
                   status = 'Concluído' AND progress_pct IS NULL AS sem_progresso,
                   end_date < start_date AS invertida
            FROM demands
        )
        SELECT status, count(*) AS total,
               count(*) FILTER (WHERE sem_fim) AS sem_data_final,
               count(*) FILTER (WHERE incompleta) AS concluidas_abaixo_100,
               count(*) FILTER (WHERE sem_progresso) AS concluidas_sem_progresso,
               count(*) FILTER (WHERE invertida) AS datas_invertidas,
               count(*) FILTER (WHERE sem_fim OR incompleta OR sem_progresso OR invertida) AS revisar
        FROM sinais GROUP BY status
    """)

    op.execute("""
        CREATE VIEW vw_criticidade_demandas AS
        WITH niveis AS (
            SELECT id, project_id, area_id, status, impact, urgency, effort, exclusive, progress_pct,
                   end_date IS NULL AS sem_data_final,
                   CASE impact WHEN 'Baixo' THEN 1 WHEN 'Médio' THEN 2
                               WHEN 'Alto' THEN 3 WHEN 'Crítico' THEN 4 END
                 + CASE urgency WHEN 'Baixa' THEN 1 WHEN 'Média' THEN 2
                                WHEN 'Alta' THEN 3 WHEN 'Crítica' THEN 4 END AS pontos
            FROM demands
            WHERE status IN ('Planejamento', 'Em Andamento')
        )
        SELECT id AS demanda_id, project_id, area_id, status, impact, urgency, effort, exclusive,
               progress_pct, sem_data_final, pontos,
               CASE WHEN pontos IS NULL THEN 'Não classificada'
                    WHEN pontos >= 7 THEN 'Crítica'
                    WHEN pontos >= 5 THEN 'Alta'
                    WHEN pontos = 4 THEN 'Média'
                    ELSE 'Baixa' END AS criticidade
        FROM niveis
    """)


def downgrade():
    op.execute("DROP VIEW vw_criticidade_demandas")
    op.execute("DROP VIEW vw_qualidade_cadastro")
    op.execute("DROP VIEW vw_concentracao_projeto")
    op.execute("DROP VIEW vw_carteira_area")
