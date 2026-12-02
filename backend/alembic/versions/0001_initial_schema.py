"""Initial StreamPulse schema with TimescaleDB hypertable and seed data.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-02
"""

from collections.abc import Sequence
from datetime import UTC, datetime
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb;")

    op.create_table(
        "playback_events",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("schema_version", sa.SmallInteger(), nullable=False, server_default="1"),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("viewer_id", sa.String(length=128), nullable=False),
        sa.Column("video_id", sa.String(length=128), nullable=False),
        sa.Column("client_ts", sa.BigInteger(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("playhead_ms", sa.BigInteger(), nullable=False),
        sa.Column("device_type", sa.String(length=32), nullable=False),
        sa.Column("os", sa.String(length=64), nullable=False),
        sa.Column("os_version", sa.String(length=32), nullable=False),
        sa.Column("browser", sa.String(length=64), nullable=False),
        sa.Column("browser_version", sa.String(length=32), nullable=False),
        sa.Column("player_name", sa.String(length=64), nullable=False),
        sa.Column("player_version", sa.String(length=32), nullable=False),
        sa.Column("cdn", sa.String(length=32), nullable=False),
        sa.Column("region", sa.String(length=32), nullable=False),
        sa.Column("country", sa.String(length=8), nullable=False),
        sa.Column("isp", sa.String(length=64), nullable=False),
        sa.Column("connection_type", sa.String(length=32), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.PrimaryKeyConstraint("event_id", "received_at"),
    )
    op.create_index("ix_playback_events_session_seq", "playback_events", ["session_id", "seq"])
    op.create_index(
        "ix_playback_events_event_type_received",
        "playback_events",
        ["event_type", "received_at"],
    )
    op.create_index("ix_playback_events_event_id", "playback_events", ["event_id"])

    op.execute(
        "SELECT create_hypertable('playback_events', 'received_at', if_not_exists => TRUE);"
    )
    op.execute(
        """
        ALTER TABLE playback_events SET (
            timescaledb.compress,
            timescaledb.compress_segmentby = 'session_id'
        );
        """
    )
    op.execute(
        "SELECT add_compression_policy('playback_events', INTERVAL '7 days', if_not_exists => TRUE);"
    )
    op.execute(
        "SELECT add_retention_policy('playback_events', INTERVAL '30 days', if_not_exists => TRUE);"
    )

    op.create_table(
        "sessions",
        sa.Column("session_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("viewer_id", sa.String(length=128), nullable=False),
        sa.Column("video_id", sa.String(length=128), nullable=False),
        sa.Column("device_type", sa.String(length=32), nullable=False),
        sa.Column("os", sa.String(length=64), nullable=False),
        sa.Column("os_version", sa.String(length=32), nullable=False),
        sa.Column("browser", sa.String(length=64), nullable=False),
        sa.Column("browser_version", sa.String(length=32), nullable=False),
        sa.Column("player_name", sa.String(length=64), nullable=False),
        sa.Column("player_version", sa.String(length=32), nullable=False),
        sa.Column("cdn", sa.String(length=32), nullable=False),
        sa.Column("region", sa.String(length=32), nullable=False),
        sa.Column("country", sa.String(length=8), nullable=False),
        sa.Column("isp", sa.String(length=64), nullable=False),
        sa.Column("connection_type", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_event_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("autoplay", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "has_play_requested", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("has_first_frame", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("startup_time_ms", sa.BigInteger(), nullable=True),
        sa.Column("is_ebvs", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_vsf", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("playing_time_ms", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("stall_time_ms", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("stall_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("initial_buffer_ms", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("seek_buffer_ms", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("bitrate_weighted_sum", sa.Double(), nullable=False, server_default="0"),
        sa.Column("bitrate_duration_ms", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("avg_bitrate_kbps", sa.Double(), nullable=True),
        sa.Column("abr_switches", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "resolution_time_ms",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("fatal_error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("non_fatal_error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "error_codes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("qoe_score", sa.Double(), nullable=True),
        sa.Column("last_seq", sa.Integer(), nullable=False, server_default="-1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sessions_viewer_id", "sessions", ["viewer_id"])
    op.create_index("ix_sessions_video_id", "sessions", ["video_id"])
    op.create_index("ix_sessions_started_at", "sessions", ["started_at"])
    op.create_index("ix_sessions_last_event_at", "sessions", ["last_event_at"])
    op.create_index("ix_sessions_last_heartbeat_at", "sessions", ["last_heartbeat_at"])
    op.create_index(
        "ix_sessions_dims", "sessions", ["cdn", "device_type", "region", "connection_type"]
    )
    op.create_index("ix_sessions_status_last_event", "sessions", ["status", "last_event_at"])

    op.create_table(
        "error_catalog",
        sa.Column("code", sa.String(length=64), primary_key=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
    )
    op.create_index("ix_error_catalog_category", "error_catalog", ["category"])

    op.create_table(
        "alert_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False, unique=True),
        sa.Column("metric", sa.String(length=64), nullable=False),
        sa.Column("comparator", sa.String(length=8), nullable=False),
        sa.Column("threshold", sa.Double(), nullable=False),
        sa.Column("window_minutes", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("group_by", sa.String(length=32), nullable=True),
        sa.Column("min_sessions", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("for_evaluations", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("clear_evaluations", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="warning"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notify_webhook_url", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "rule_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("alert_rules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fingerprint", sa.String(length=256), nullable=False),
        sa.Column(
            "scope",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("state", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("value", sa.Double(), nullable=False),
        sa.Column("threshold", sa.Double(), nullable=False),
        sa.Column("consecutive_breaches", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consecutive_clears", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by", sa.String(length=128), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_alerts_fingerprint", "alerts", ["fingerprint"])
    op.create_index("ix_alerts_state_started", "alerts", ["state", "started_at"])

    # Seed error_catalog
    error_catalog_table = sa.table(
        "error_catalog",
        sa.column("code", sa.String),
        sa.column("category", sa.String),
        sa.column("severity", sa.String),
        sa.column("description", sa.Text),
        sa.column("suggested_action", sa.Text),
    )
    op.bulk_insert(
        error_catalog_table,
        [
            {
                "code": "NET_TIMEOUT",
                "category": "NETWORK",
                "severity": "warning",
                "description": "Segment or manifest request timed out before receiving bytes.",
                "suggested_action": "Check viewer connection type and regional CDN edge latency.",
            },
            {
                "code": "NET_DNS_FAIL",
                "category": "NETWORK",
                "severity": "fatal",
                "description": "DNS resolution failed for media CDN hostname.",
                "suggested_action": "Verify CDN DNS health and ISP resolver status in affected region.",
            },
            {
                "code": "NET_CONN_RESET",
                "category": "NETWORK",
                "severity": "warning",
                "description": "TCP/TLS connection was reset mid-transfer.",
                "suggested_action": "Inspect mobile/3G packet loss or edge keep-alive timeouts.",
            },
            {
                "code": "CDN_403_FORBIDDEN",
                "category": "CDN_HTTP_4XX",
                "severity": "fatal",
                "description": "CDN rejected segment request with HTTP 403 (expired/invalid token).",
                "suggested_action": "Check signed URL token TTL and clock skew on auth service.",
            },
            {
                "code": "CDN_404_NOT_FOUND",
                "category": "CDN_HTTP_4XX",
                "severity": "fatal",
                "description": "Requested media segment or playlist returned HTTP 404.",
                "suggested_action": "Verify origin packager upload and CDN cache invalidation.",
            },
            {
                "code": "CDN_502_BAD_GATEWAY",
                "category": "CDN_HTTP_5XX",
                "severity": "fatal",
                "description": "CDN edge received an invalid response from origin shield.",
                "suggested_action": "Fail over traffic away from affected CDN or inspect origin health.",
            },
            {
                "code": "CDN_503_UNAVAILABLE",
                "category": "CDN_HTTP_5XX",
                "severity": "fatal",
                "description": "CDN edge or origin returned HTTP 503 Service Unavailable.",
                "suggested_action": "Shift traffic to healthy CDN and check origin capacity.",
            },
            {
                "code": "MANIFEST_PARSE_ERR",
                "category": "MANIFEST",
                "severity": "fatal",
                "description": "HLS/DASH manifest could not be parsed by the player.",
                "suggested_action": "Validate recent packager output and manifest syntax.",
            },
            {
                "code": "MEDIA_DECODE_ERR",
                "category": "MEDIA_DECODE",
                "severity": "fatal",
                "description": "Hardware/software media decoder failed to decode video frames.",
                "suggested_action": "Check recent player version release or H.264/HEVC codec profile.",
            },
            {
                "code": "DRM_LICENSE_FAIL",
                "category": "DRM_LICENSE",
                "severity": "fatal",
                "description": "Widevine/FairPlay/PlayReady license request failed or timed out.",
                "suggested_action": "Check DRM license server health, TLS certs, and quota.",
            },
            {
                "code": "PLAYER_INTERNAL_ERR",
                "category": "PLAYER_INTERNAL",
                "severity": "fatal",
                "description": "Unhandled exception in player state machine or MSE buffer append.",
                "suggested_action": "Inspect player version stack traces and browser compatibility.",
            },
            {
                "code": "UNKNOWN_ERR",
                "category": "UNKNOWN",
                "severity": "warning",
                "description": "Unclassified playback error reported by player SDK.",
                "suggested_action": "Review raw error payload in session timeline and update catalog.",
            },
        ],
    )

    # Seed default alert_rules
    now = datetime.now(UTC)
    alert_rules_table = sa.table(
        "alert_rules",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("metric", sa.String),
        sa.column("comparator", sa.String),
        sa.column("threshold", sa.Double),
        sa.column("window_minutes", sa.Integer),
        sa.column("group_by", sa.String),
        sa.column("min_sessions", sa.Integer),
        sa.column("for_evaluations", sa.Integer),
        sa.column("clear_evaluations", sa.Integer),
        sa.column("severity", sa.String),
        sa.column("enabled", sa.Boolean),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        alert_rules_table,
        [
            {
                "id": uuid.uuid4(),
                "name": "High Startup Latency (p95 VST > 4s)",
                "metric": "vst_p95_ms",
                "comparator": "gt",
                "threshold": 4000.0,
                "window_minutes": 5,
                "group_by": None,
                "min_sessions": 20,
                "for_evaluations": 2,
                "clear_evaluations": 2,
                "severity": "warning",
                "enabled": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.uuid4(),
                "name": "High Rebuffer Ratio (> 2% per CDN)",
                "metric": "rebuffer_ratio",
                "comparator": "gt",
                "threshold": 0.02,
                "window_minutes": 5,
                "group_by": "cdn",
                "min_sessions": 20,
                "for_evaluations": 2,
                "clear_evaluations": 2,
                "severity": "critical",
                "enabled": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.uuid4(),
                "name": "High Video Start Failure Rate (> 2%)",
                "metric": "vsf_rate",
                "comparator": "gt",
                "threshold": 0.02,
                "window_minutes": 5,
                "group_by": None,
                "min_sessions": 20,
                "for_evaluations": 2,
                "clear_evaluations": 2,
                "severity": "critical",
                "enabled": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.uuid4(),
                "name": "High Exit Before Video Start (> 5%)",
                "metric": "ebvs_rate",
                "comparator": "gt",
                "threshold": 0.05,
                "window_minutes": 5,
                "group_by": None,
                "min_sessions": 20,
                "for_evaluations": 2,
                "clear_evaluations": 2,
                "severity": "warning",
                "enabled": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.uuid4(),
                "name": "High Fatal Error Rate (> 1% per player version)",
                "metric": "fatal_error_rate",
                "comparator": "gt",
                "threshold": 0.01,
                "window_minutes": 5,
                "group_by": "player_version",
                "min_sessions": 20,
                "for_evaluations": 2,
                "clear_evaluations": 2,
                "severity": "critical",
                "enabled": True,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.uuid4(),
                "name": "Bitrate Drop > 30% vs Trailing 1h (per CDN)",
                "metric": "avg_bitrate_drop_pct",
                "comparator": "gt",
                "threshold": 30.0,
                "window_minutes": 5,
                "group_by": "cdn",
                "min_sessions": 20,
                "for_evaluations": 2,
                "clear_evaluations": 2,
                "severity": "warning",
                "enabled": True,
                "created_at": now,
                "updated_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("alerts")
    op.drop_table("alert_rules")
    op.drop_table("error_catalog")
    op.drop_table("sessions")
    op.drop_table("playback_events")
