"""Session ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Double, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SessionRecord(Base):
    """Per-session aggregated QoE state and metrics."""

    __tablename__ = "sessions"

    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    viewer_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    video_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    device_type: Mapped[str] = mapped_column(String(32), nullable=False)
    os: Mapped[str] = mapped_column(String(64), nullable=False)
    os_version: Mapped[str] = mapped_column(String(32), nullable=False)
    browser: Mapped[str] = mapped_column(String(64), nullable=False)
    browser_version: Mapped[str] = mapped_column(String(32), nullable=False)
    player_name: Mapped[str] = mapped_column(String(64), nullable=False)
    player_version: Mapped[str] = mapped_column(String(32), nullable=False)
    cdn: Mapped[str] = mapped_column(String(32), nullable=False)
    region: Mapped[str] = mapped_column(String(32), nullable=False)
    country: Mapped[str] = mapped_column(String(8), nullable=False)
    isp: Mapped[str] = mapped_column(String(64), nullable=False)
    connection_type: Mapped[str] = mapped_column(String(32), nullable=False)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_event_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    autoplay: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_play_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_first_frame: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    startup_time_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    is_ebvs: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_vsf: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    playing_time_ms: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    stall_time_ms: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    stall_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    initial_buffer_ms: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    seek_buffer_ms: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    bitrate_weighted_sum: Mapped[float] = mapped_column(Double, nullable=False, default=0.0)
    bitrate_duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    avg_bitrate_kbps: Mapped[float | None] = mapped_column(Double, nullable=True)
    abr_switches: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resolution_time_ms: Mapped[dict[str, int]] = mapped_column(
        JSONB, nullable=False, default=dict
    )

    fatal_error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    non_fatal_error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_codes: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    qoe_score: Mapped[float | None] = mapped_column(Double, nullable=True)
    last_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=-1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        Index("ix_sessions_dims", "cdn", "device_type", "region", "connection_type"),
        Index("ix_sessions_status_last_event", "status", "last_event_at"),
    )
