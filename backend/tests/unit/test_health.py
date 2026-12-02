"""Unit tests for health endpoints and request ID middleware."""

import httpx
import pytest

from app.api import health as health_module
from app.main import app


@pytest.mark.asyncio
async def test_healthz_returns_ok() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/healthz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "streampulse-api"
    assert "X-Request-ID" in response.headers


@pytest.mark.asyncio
async def test_readyz_returns_ready_when_db_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _db_ok() -> bool:
        return True

    monkeypatch.setattr(health_module, "check_db_health", _db_ok)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == "ok"


@pytest.mark.asyncio
async def test_readyz_returns_503_when_db_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _db_down() -> bool:
        return False

    monkeypatch.setattr(health_module, "check_db_health", _db_down)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/readyz")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] == "unavailable"


@pytest.mark.asyncio
async def test_request_id_echoed_when_provided() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/healthz", headers={"X-Request-ID": "req-12345"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-12345"
