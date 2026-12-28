from datetime import date

import pytest

from backend.models import Area, Demand, Project
from backend.tests.test_access import login
from backend.tests.test_api_database import api_access as api_access
from backend.tests.test_auth import anyio_backend as anyio_backend, application as application, browser
from backend.tests.test_schema import migrated as migrated


pytestmark = pytest.mark.anyio
PRIVATE = {"assignee", "requester", "objective", "notes"}


@pytest.fixture
def sample(application, api_access):
    conn, role, schema = api_access
    assert schema.startswith("test_")
    conn.exec_driver_sql("SET LOCAL ROLE NONE")
    try:
        def add(model, **values):
            return conn.scalar(model.__table__.insert().values(**values).returning(model.id))

        project = add(Project, name="Beta")
        other = add(Project, name="Alfa")
        area = add(Area, name="TI")
        add(Area, name="Dados")
        first = add(Demand, project_id=project, area_id=area, source_item="001",
                    status="Planejamento", impact="Alto", urgency="Alta", effort="Baixo",
                    exclusive=False, progress_pct=0, source_priority=0, estimated_days=4,
                    requester="Pessoa A", assignee="Pessoa B", notes="Interno",
                    objective="Objetivo", start_date=date(2025, 1, 2))
        second = add(Demand, project_id=project, area_id=area, source_item="1",
                     status="Planejamento", exclusive=True)
        third = add(Demand, project_id=other, status="Suspenso")
    finally:
        conn.exec_driver_sql(f"SET LOCAL ROLE {role}")
    return first, second, third, project, area


async def test_anonymous_queries(application):
    app, _ = application
    async with browser(app) as client:
        for path in ("/demandas", "/demandas/1", "/projetos", "/areas"):
            assert (await client.get(path)).status_code == 401


@pytest.mark.parametrize("name", ["viewer", "admin"])
async def test_queries_by_role(application, sample, name):
    first, _, third, _, _ = sample
    app, password = application
    async with browser(app) as client:
        await login(client, name, password)
        result = await client.get("/demandas")
        assert result.status_code == 200
        assert result.headers["cache-control"] == "no-store"
        page = result.json()
        assert (page["page"], page["page_size"], page["total"]) == (1, 10, 3)
        assert len(page["items"]) == 3
        assert all(PRIVATE.isdisjoint(item) for item in page["items"])
        assert "Pessoa A" not in result.text
        detail = (await client.get(f"/demandas/{first}")).json()
        assert detail["progress_pct"] == 0 and detail["source_priority"] == 0
        assert detail["start_date"] == "2025-01-02" and detail["end_date"] is None
        assert detail["project_name"] == "Beta" and detail["area_name"] == "TI"
        if name == "admin":
            assert PRIVATE <= set(detail) and detail["requester"] == "Pessoa A"
        else:
            assert PRIVATE.isdisjoint(detail)
        manual = (await client.get(f"/demandas/{third}")).json()
        assert manual["source_item"] is None and manual["area_name"] is None
        for path, names in (("/projetos", ["Alfa", "Beta"]), ("/areas", ["Dados", "TI"])):
            rows = (await client.get(path)).json()
            assert [r["name"] for r in rows] == names
            assert all(set(r) == {"id", "name"} for r in rows)


@pytest.mark.parametrize("name", ["viewer", "admin"])
async def test_filter_by_id(application, sample, name):
    imported, _, manual, *_ = sample
    app, password = application
    async with browser(app) as client:
        await login(client, name, password)
        # O mesmo filtro encontra registros com e sem ITEM na planilha.
        for key, item in ((imported, "001"), (manual, None)):
            result = await client.get("/demandas", params={"id": key})
            assert result.status_code == 200
            page = result.json()
            assert page["total"] == 1
            assert [(row["id"], row["source_item"]) for row in page["items"]] == [(key, item)]
        result = await client.get("/demandas", params={"id": manual, "status": "Planejamento"})
        assert result.json()["total"] == 0
        result = await client.get("/demandas", params={"id": max(imported, manual) + 100})
        assert result.json()["items"] == []


async def test_combined_filters(application, sample):
    first, second, _, project, area = sample
    app, password = application
    async with browser(app) as client:
        await login(client, "viewer", password)
        filters = dict(status="Planejamento", project_id=project, area_id=area,
                       impact="Alto", urgency="Alta", effort="Baixo", exclusive=False)
        page = (await client.get("/demandas", params=filters)).json()
        assert page["total"] == 1 and page["items"][0]["id"] == first
        for field, value in (("status", "Suspenso"), ("project_id", project + 100),
                             ("area_id", area + 100), ("impact", "Baixo"),
                             ("urgency", "Baixa"), ("effort", "Alto"), ("exclusive", True)):
            page = (await client.get("/demandas", params={**filters, field: value})).json()
            assert page["total"] == 0 and page["items"] == []
        for item, key in (("001", first), ("1", second)):
            page = (await client.get("/demandas", params={"source_item": item})).json()
            assert page["total"] == 1 and page["items"][0]["id"] == key


async def test_pagination_after_filter(application, sample):
    first, second, *_ = sample
    app, password = application
    async with browser(app) as client:
        await login(client, "viewer", password)
        for number, expected in ((1, [second]), (2, [first]), (3, [])):
            params = dict(status="Planejamento", page=number, page_size=1)
            page = (await client.get("/demandas", params=params)).json()
            assert page["total"] == 2 and page["page"] == number and page["page_size"] == 1
            assert [item["id"] for item in page["items"]] == expected


async def test_invalid_parameters_and_missing_demand(application):
    app, password = application
    async with browser(app) as client:
        await login(client, "viewer", password)
        assert (await client.get("/demandas/1")).status_code == 404
        for suffix in ("/0", "/abc", "?id=0", "?id=-1", "?id=2147483648", "?id=abc",
                       "?page=0", "?page_size=101", "?area_id=-1",
                       "?status=inexistente", "?role=admin", "?source_item=x"):
            assert (await client.get("/demandas" + suffix)).status_code == 422
        assert (await client.get("/demandas")).json()["total"] == 0
