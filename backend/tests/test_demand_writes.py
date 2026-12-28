import pytest
from sqlalchemy import select

from backend.models import Demand
from backend.tests.test_access import login
from backend.tests.test_api_database import api_access as api_access
from backend.tests.test_auth import anyio_backend as anyio_backend, application as application, browser
from backend.tests.test_demands import sample as sample
from backend.tests.test_schema import migrated as migrated
from tratamento.persistence import persist_records


pytestmark = pytest.mark.anyio


def snapshot(conn):
    return conn.execute(select(Demand.__table__).order_by(Demand.id)).all()


@pytest.mark.parametrize("actor,code", [("anonymous", 401), ("viewer", 403), ("foreign", 403)])
async def test_denied_writes(application, sample, api_access, actor, code):
    app, password = application
    conn, _, _ = api_access
    before = snapshot(conn)
    path = f"/demandas/{sample[0]}"
    async with browser(app) as client:
        if actor == "viewer":
            await login(client, "viewer", password)
        if actor == "foreign":
            await login(client, "admin", password)
            client.headers["origin"] = "https://other.invalid"
        data = {"status": "Planejamento", "project_id": sample[3]}
        assert (await client.post("/demandas", json=data)).status_code == code
        assert (await client.patch(path, json={"status": "Suspenso"})).status_code == code
        assert (await client.delete(path)).status_code == code
    assert snapshot(conn) == before


async def test_manual_crud(application, sample):
    app, password = application
    async with browser(app) as client:
        await login(client, "admin", password)
        data = dict(project_id=sample[3], status="Planejamento", area_id=sample[4],
                    notes="  teste  ", start_date="2026-01-01", progress_pct=0, exclusive=False)
        created = await client.post("/demandas", json=data)
        assert created.status_code == 201
        row = created.json()
        assert row["source_item"] is None and row["notes"] == "teste"
        assert row["exclusive"] is False and row["progress_pct"] == 0
        path = created.headers["location"]
        assert path == f"/demandas/{row['id']}"
        assert (await client.get(path)).json() == row
        patch = dict(status="Em Andamento", progress_pct=72.5, notes=None, area_id=None)
        changed = await client.patch(path, json=patch)
        assert changed.status_code == 200
        updated = changed.json()
        assert updated["progress_pct"] == 72.5 and updated["status"] == "Em Andamento"
        assert updated["notes"] is None and updated["area_name"] is None
        assert updated["created_at"] == row["created_at"] and updated["exclusive"] is False
        assert (await client.get(path)).json() == updated
        deleted = await client.delete(path)
        assert deleted.status_code == 204 and not deleted.content
        assert (await client.get(path)).status_code == 404
        assert (await client.delete(path)).status_code == 404
        assert (await client.patch(path, json=patch)).status_code == 404


async def test_invalid_inputs_and_protected_fields(application, sample, api_access):
    app, password = application
    conn, _, _ = api_access
    before = snapshot(conn)
    path = f"/demandas/{sample[0]}"
    data = {"project_id": sample[3], "status": "Planejamento"}
    async with browser(app) as client:
        await login(client, "admin", password)
        assert (await client.post("/demandas", json={})).status_code == 422
        assert (await client.patch(path, json={})).status_code == 422
        for invalid in (
            {"source_item": "002"}, {"id": 77}, {"created_at": None}, {"updated_at": None},
            {"role": "admin"}, {"project_id": None}, {"status": None}, {"status": "Outro"},
            {"estimated_days": -1}, {"progress_pct": 101}, {"progress_pct": -1},
            {"exclusive": "false"}, {"area_id": 0}, {"notes": "a\x00b"},
            {"start_date": "2026-04-02", "end_date": "2026-04-01"},
        ):
            assert (await client.post("/demandas", json={**data, **invalid})).status_code == 422
            assert (await client.patch(path, json=invalid)).status_code == 422
        # A data inicial já existente também participa da validação.
        assert (await client.patch(path, json={"end_date": "2025-01-01"})).status_code == 422
    assert snapshot(conn) == before


async def test_unknown_references_roll_back(application, sample, api_access):
    app, password = application
    conn, _, _ = api_access
    before = snapshot(conn)
    async with browser(app) as client:
        await login(client, "admin", password)
        for field in ("project_id", "area_id"):
            data = {"project_id": sample[3], "status": "Suspenso", "notes": "privado"}
            data[field] = 2147483647
            for result in (await client.post("/demandas", json=data),
                           await client.patch(f"/demandas/{sample[0]}", json=data)):
                assert result.status_code == 422 and "privado" not in result.text
        assert (await client.get("/demandas")).status_code == 200
    assert snapshot(conn) == before


async def test_import_after_edit_and_delete(application, sample, api_access):
    app, password = application
    conn, role, schema = api_access
    assert schema.startswith("test_")
    path = f"/demandas/{sample[0]}"

    def reload_item():
        # A carga é independente da conta usada nas requisições.
        conn.exec_driver_sql("SET LOCAL ROLE NONE")
        try:
            return persist_records(conn, [dict(source_item="001", project_name="Beta",
                                               area_name="TI", status="Planejamento")])
        finally:
            conn.exec_driver_sql(f"SET LOCAL ROLE {role}")

    async with browser(app) as client:
        await login(client, "admin", password)
        changed = await client.patch(path, json={"status": "Suspenso"})
        assert changed.status_code == 200 and changed.json()["source_item"] == "001"
        assert reload_item() == 0
        assert (await client.get(path)).json()["status"] == "Suspenso"
        assert (await client.delete(path)).status_code == 204
        assert reload_item() == 1
        page = (await client.get("/demandas?source_item=001")).json()
        assert page["total"] == 1 and page["items"][0]["id"] != sample[0]
