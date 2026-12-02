"""Event validation, enrichment, and idempotent TimescaleDB ingestion."""

import json
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from user_agents import parse as parse_ua

from app.models.playback_event import PlaybackEvent
from app.schemas.events import (
    BatchIngestResponse,
    EventValidationError,
    PlaybackEventIn,
)

logger = logging.getLogger(__name__)

REGION_COUNTRY_STUB: dict[str, str] = {
    "us-east": "US",
    "us-west": "US",
    "eu-west": "GB",
    "eu-central": "DE",
    "ap-south": "IN",
    "ap-northeast": "JP",
    "sa-east": "BR",
}


def enrich_event_context(event: PlaybackEventIn, user_agent_header: str | None) -> dict[str, Any]:
    """Enrich context with UA parsing and geo stub when client sends placeholders."""
    ctx = event.context.model_dump()
    if user_agent_header and (ctx["os"] == "unknown" or ctx["browser"] == "unknown"):
        parsed = parse_ua(user_agent_header)
        if ctx["os"] == "unknown" and parsed.os.family:
            ctx["os"] = parsed.os.family[:64]
            ctx["os_version"] = (parsed.os.version_string or "0")[:32]
        if ctx["browser"] == "unknown" and parsed.browser.family:
            ctx["browser"] = parsed.browser.family[:64]
            ctx["browser_version"] = (parsed.browser.version_string or "0")[:32]

    if ctx["country"] in ("XX", "ZZ", ""):
        ctx["country"] = REGION_COUNTRY_STUB.get(ctx["region"], "US")
    return ctx


def validate_event_batch(
    raw_events: list[dict[str, Any]],
) -> tuple[list[PlaybackEventIn], list[EventValidationError]]:
    """Validate raw event dicts individually, returning valid events and per-event errors."""
    valid: list[PlaybackEventIn] = []
    errors: list[EventValidationError] = []

    for idx, raw in enumerate(raw_events):
        raw_id = str(raw.get("event_id")) if isinstance(raw, dict) and "event_id" in raw else None
        try:
            valid.append(PlaybackEventIn.model_validate(raw))
        except ValidationError as exc:
            first_err = exc.errors()[0] if exc.errors() else {"msg": str(exc)}
            loc = ".".join(str(part) for part in first_err.get("loc", ()))
            msg = f"{loc}: {first_err.get('msg', 'invalid')}" if loc else str(first_err.get("msg"))
            errors.append(EventValidationError(index=idx, event_id=raw_id, error=msg))
    return valid, errors


async def ingest_event_batch(
    db: AsyncSession,
    raw_events: list[dict[str, Any]],
    user_agent_header: str | None = None,
) -> BatchIngestResponse:
    """Validate, enrich, deduplicate, and insert a batch of playback events."""
    valid_events, errors = validate_event_batch(raw_events)
    if not valid_events:
        return BatchIngestResponse(
            accepted=0,
            duplicates=0,
            rejected=len(errors),
            errors=errors,
        )

    # Deduplicate within the incoming batch first
    seen_in_batch: set[UUID] = set()
    unique_events: list[PlaybackEventIn] = []
    batch_dups = 0
    for ev in valid_events:
        if ev.event_id in seen_in_batch:
            batch_dups += 1
        else:
            seen_in_batch.add(ev.event_id)
            unique_events.append(ev)

    # Check already-ingested event_ids in DB (TimescaleDB hypertable PK includes received_at)
    candidate_ids = [ev.event_id for ev in unique_events]
    existing_result = await db.execute(
        select(PlaybackEvent.event_id).where(PlaybackEvent.event_id.in_(candidate_ids))
    )
    existing_ids = set(existing_result.scalars().all())

    to_insert = [ev for ev in unique_events if ev.event_id not in existing_ids]
    db_dups = len(unique_events) - len(to_insert)
    total_dups = batch_dups + db_dups

    if to_insert:
        received_at = datetime.now(UTC)
        rows = []
        session_ids: set[str] = set()
        for ev in to_insert:
            ctx = enrich_event_context(ev, user_agent_header)
            session_ids.add(str(ev.session_id))
            rows.append(
                {
                    "event_id": ev.event_id,
                    "received_at": received_at,
                    "schema_version": ev.schema_version,
                    "event_type": ev.event_type.value,
                    "session_id": ev.session_id,
                    "viewer_id": ev.viewer_id,
                    "video_id": ev.video_id,
                    "client_ts": ev.client_ts,
                    "seq": ev.seq,
                    "playhead_ms": ev.playhead_ms,
                    "device_type": str(ctx["device_type"]),
                    "os": ctx["os"],
                    "os_version": ctx["os_version"],
                    "browser": ctx["browser"],
                    "browser_version": ctx["browser_version"],
                    "player_name": ctx["player_name"],
                    "player_version": ctx["player_version"],
                    "cdn": ctx["cdn"],
                    "region": ctx["region"],
                    "country": ctx["country"],
                    "isp": ctx["isp"],
                    "connection_type": str(ctx["connection_type"]),
                    "payload": ev.payload,
                }
            )

        stmt = pg_insert(PlaybackEvent).values(rows).on_conflict_do_nothing(
            index_elements=["event_id", "received_at"]
        )
        await db.execute(stmt)

        notify_payload = json.dumps({"count": len(rows), "session_ids": list(session_ids)[:50]})
        await db.execute(
            text("SELECT pg_notify('playback_events_ingested', :payload)"),
            {"payload": notify_payload},
        )
        await db.commit()

    return BatchIngestResponse(
        accepted=len(to_insert),
        duplicates=total_dups,
        rejected=len(errors),
        errors=errors,
    )
