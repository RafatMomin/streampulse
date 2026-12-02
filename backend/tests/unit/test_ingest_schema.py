"""Unit tests for event schema validation, enrichment, and auth."""

import uuid
from typing import Any

import httpx
import pytest

from app.main import app
from app.schemas.events import PlaybackEventIn
from app.services.ingest.service import enrich_event_context, validate_event_batch


def make_event(
    event_type: str = "session_start",
    seq: int = 0,
    payload: dict[str, Any] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """Build a valid raw event dict for testing."""
    base: dict[str, Any] = {
        "event_id": str(uuid.uuid4()),
        "schema_version": 1,
        "event_type": event_type,
        "session_id": str(uuid.uuid4()),
        "viewer_id": "viewer-1",
        "video_id": "video-1",
        "client_ts": 1733164800000,
        "seq": seq,
        "playhead_ms": 0,
        "context": {
            "device_type": "desktop",
            "os": "Windows",
            "os_version": "11",
            "browser": "Chrome",
            "browser_version": "130.0",
            "player_name": "hls.js",
            "player_version": "1.5.0",
            "cdn": "cdn-a",
            "region": "us-east",
            "country": "US",
            "isp": "Comcast",
            "connection_type": "wifi",
        },
        "payload": payload if payload is not None else {"autoplay": True},
    }
    base.update(overrides)
    return base


def test_validate_event_batch_accepts_valid_and_reports_invalid() -> None:
    good = make_event("buffer_start", seq=2, payload={"reason": "stall"})
    bad_payload = make_event("buffer_start", seq=3, payload={"reason": "invalid_reason"})
    bad_schema = make_event("play_requested", seq=4, payload={}, schema_version=99)

    valid, errors = validate_event_batch([good, bad_payload, bad_schema])
    assert len(valid) == 1
    assert len(errors) == 2
    assert errors[0].index == 1
    assert errors[1].index == 2


def test_enrich_event_context_fills_ua_and_geo() -> None:
    raw = make_event(
        "play_requested",
        payload={},
        context={
            "device_type": "desktop",
            "os": "unknown",
            "os_version": "0",
            "browser": "unknown",
            "browser_version": "0",
            "player_name": "hls.js",
            "player_version": "1.5.0",
            "cdn": "cdn-a",
            "region": "eu-west",
            "country": "XX",
            "isp": "BT",
            "connection_type": "ethernet",
        },
    )
    ev = PlaybackEventIn.model_validate(raw)
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0"
    enriched = enrich_event_context(ev, ua)
    assert enriched["os"] != "unknown"
    assert enriched["browser"] == "Chrome"
    assert enriched["country"] == "GB"


@pytest.mark.asyncio
async def test_ingest_batch_requires_api_key() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post("/v1/events/batch", json={"events": [make_event()]})
    assert response.status_code == 401
