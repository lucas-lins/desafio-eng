import pytest

from backend.tests.test_access import login
from backend.tests.test_api_database import api_access as api_access
from backend.tests.test_auth import anyio_backend as anyio_backend, application as application, browser
from backend.tests.test_demands import sample as sample
from backend.tests.test_schema import migrated as migrated


pytestmark = pytest.mark.anyio


async def test_session_required(application):
    app, _ = application
    async with browser(app) as client:
        assert (await client.get("/insights")).status_code == 401


async def test_empty_portfolio(application):
    app, password = application
    async with browser(app) as client:
        await login(client, "viewer", password)
        response = await client.get("/insights")
        assert response.status_code == 200
        data = response.json()
        assert data["areas"] == data["projetos"] == data["criticidade"] == []
        assert data["qualidade"]["total"] == 0
        assert not any(data["qualidade"].values())


@pytest.mark.parametrize("name", ["admin", "viewer"])
async def test_portfolio(application, sample, name):
    app, password = application
    async with browser(app) as client:
        await login(client, name, password)
        response = await client.get("/insights")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        data = response.json()
        assert data["qualidade"] == {
            "total": 3, "revisar": 3, "sem_data_final": 3,
            "concluidas_abaixo_100": 0, "concluidas_sem_progresso": 0,
            "datas_invertidas": 0,
        }
        assert data["areas"] == [
            {"area": "TI", "total": 2, "esforco_elevado": 0, "dedicacao_exclusiva": 1},
            {"area": "Sem área", "total": 1, "esforco_elevado": 0, "dedicacao_exclusiva": 0},
        ]
        assert data["projetos"] == [
            {"projeto": "Beta", "total": 2, "ativas": 2, "participacao_pct": 66.67},
            {"projeto": "Alfa", "total": 1, "ativas": 0, "participacao_pct": 33.33},
        ]
        assert {n["criticidade"]: n["total"] for n in data["criticidade"]} == {
            "Alta": 1, "Não classificada": 1,
        }
        for private in ("Pessoa A", "Pessoa B", "Interno", "Objetivo", "demanda_id"):
            assert private not in response.text
