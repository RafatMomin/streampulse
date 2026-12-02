"""Integration tests for event ingestion against TimescaleDB."""

import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from testcontainers.postgres import PostgresContainer

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def pg_engine() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Start a TimescaleDB container and initialize schema."""
    with PostgresContainer("timescale/timescaledb:latest-pg16") as pg:
        sync_url = pg.get_connection_url()
        async_url = sync_url.replace("postgresql+psycopg2://", "postgresql+asyncpg://").replace(
            "postgresql://", "postgresql+asyncpg://"
        )
        engine = create_async_engine(async_url)
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb;"))
            await conn.run_sync(Base.metadata.create_all)
            await conn.execute(
                text(
                    "SELECT create_hypertable("
                    "'playback_events', 'received_at', if_not_exists => TRUE);"
                )
            )
        factory = async_sessionmaker(engine, expire_on_commit=False)
        yield factory
        await engine.dispose()


@pytest.mark.asyncio(loop_scope="module")
async def test_batch_ingest_idempotent_and_out_of_order(
    pg_engine: async_sessionmaker[AsyncSession],
) -> None:
    async def override_db() -> AsyncIterator[AsyncSession]:
        async with pg_engine() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    settings = get_settings()
    session_id = str(uuid.uuid4())
    ev0_id = str(uuid.uuid4())
    ev2_id = str(uuid.uuid4())
    ev1_id = str(uuid.uuid4())

    def make_ev(
        event_id: str, event_type: str, seq: int, payload: dict[str, object]
    ) -> dict[str, object]:
        return {
            "event_id": event_id,
            "schema_version": 1,
            "event_type": event_type,
            "session_id": session_id,
            "viewer_id": "v-int-1",
            "video_id": "vid-int-1",
            "client_ts": 1733164800000 + seq * 1000,
            "seq": seq,
            "playhead_ms": seq * 1000,
            "context": {
                "device_type": "desktop",
                "os": "Linux",
                "os_version": "6.8",
                "browser": "Firefox",
                "browser_version": "131.0",
                "player_name": "hls.js",
                "player_version": "1.5.0",
                "cdn": "cdn-a",
                "region": "us-east",
                "country": "US",
                "isp": "Verizon",
                "connection_type": "ethernet",
            },
            "payload": payload,
        }

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            # Send seq 0 and seq 2 first (out of order), plus a duplicate of ev0_id
            resp1 = await client.post(
                "/v1/events/batch",
                headers={"X-API-Key": settings.ingest_api_key},
                json={
                    "events": [
                        make_ev(ev0_id, "session_start", 0, {"autoplay": False}),
                        make_ev(ev2_id, "first_frame", 2, {}),
                        make_ev(ev0_id, "session_start", 0, {"autoplay": False}),
                    ]
                },
            )
            assert resp1.status_code == 202
            body1 = resp1.json()
            assert body1["accepted"] == 2
            assert body1["duplicates"] == 1
            assert body1["rejected"] == 0

            # Re-send ev2_id (cross-batch duplicate) + ev1_id (late out-of-order) + 1 invalid event
            bad = make_ev(str(uuid.uuid4()), "buffer_start", 3, {"reason": "bad"})
            resp2 = await client.post(
                "/v1/events/batch",
                headers={"X-API-Key": settings.ingest_api_key},
                json={
                    "events": [
                        make_ev(ev2_id, "first_frame", 2, {}),
                        make_ev(ev1_id, "play_requested", 1, {}),
                        bad,
                    ]
                },
            )
            assert resp2.status_code == 202
            body2 = resp2.json()
            assert body2["accepted"] == 1
            assert body2["duplicates"] == 1
            assert body2["rejected"] == 1

        async with pg_engine() as db:
            res = await db.execute(
                text("SELECT seq FROM playback_events WHERE session_id = :sid ORDER BY seq ASC"),
                {"sid": session_id},
            )
            seqs = [row[0] for row in res.fetchall()]
            assert seqs == [0, 1, 2]
    finally:
        app.dependency_overrides.clear()
