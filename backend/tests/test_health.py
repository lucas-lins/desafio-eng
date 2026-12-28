import asyncio

from httpx import ASGITransport, AsyncClient

from backend.main import app


async def request_health(method):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.request(method, "/health")


def test_public_health():
    response = asyncio.run(request_health("GET"))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_rejects_writes():
    assert asyncio.run(request_health("POST")).status_code == 405
