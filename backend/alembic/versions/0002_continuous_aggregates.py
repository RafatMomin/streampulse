"""TimescaleDB continuous aggregates metrics_1m and metrics_1h.

Revision ID: 0002_continuous_aggregates
Revises: 0001_initial_schema
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_continuous_aggregates"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE MATERIALIZED VIEW IF NOT EXISTS metrics_1m
            WITH (timescaledb.continuous) AS
            SELECT
                time_bucket('1 minute', received_at) AS bucket,
                cdn,
                device_type,
                region,
                connection_type,
                player_version,
                video_id,
                os,
                browser,
                COUNT(*) AS event_count,
                COUNT(*) FILTER (WHERE event_type = 'session_start') AS session_starts,
                COUNT(*) FILTER (WHERE event_type = 'play_requested') AS play_requests,
                COUNT(*) FILTER (WHERE event_type = 'first_frame') AS first_frames,
                COUNT(*) FILTER (
                    WHERE event_type = 'buffer_start' AND payload->>'reason' = 'stall'
                ) AS stall_events,
                COUNT(*) FILTER (WHERE event_type = 'heartbeat') AS heartbeat_count,
                COALESCE(
                    SUM((payload->>'bitrate_kbps')::double precision)
                    FILTER (WHERE event_type = 'heartbeat'),
                    0.0
                ) AS heartbeat_bitrate_sum,
                COUNT(*) FILTER (
                    WHERE event_type = 'bitrate_change'
                      AND COALESCE((payload->>'from_kbps')::int, 0) > 0
                ) AS abr_switch_count,
                COUNT(*) FILTER (
                    WHERE event_type = 'error' AND (payload->>'fatal')::boolean = true
                ) AS fatal_error_count,
                COUNT(*) FILTER (
                    WHERE event_type = 'error' AND COALESCE((payload->>'fatal')::boolean, false) = false
                ) AS non_fatal_error_count,
                COALESCE(
                    SUM(EXTRACT(EPOCH FROM received_at) * 1000.0 - client_ts),
                    0.0
                ) AS ingest_lag_ms_sum
            FROM playback_events
            GROUP BY
                bucket, cdn, device_type, region, connection_type,
                player_version, video_id, os, browser
            WITH NO DATA;
            """
        )
        op.execute(
            """
            SELECT add_continuous_aggregate_policy(
                'metrics_1m',
                start_offset => INTERVAL '2 hours',
                end_offset => INTERVAL '10 seconds',
                schedule_interval => INTERVAL '1 minute',
                if_not_exists => TRUE
            );
            """
        )

        op.execute(
            """
            CREATE MATERIALIZED VIEW IF NOT EXISTS metrics_1h
            WITH (timescaledb.continuous) AS
            SELECT
                time_bucket('1 hour', received_at) AS bucket,
                cdn,
                device_type,
                region,
                connection_type,
                player_version,
                video_id,
                os,
                browser,
                COUNT(*) AS event_count,
                COUNT(*) FILTER (WHERE event_type = 'session_start') AS session_starts,
                COUNT(*) FILTER (WHERE event_type = 'play_requested') AS play_requests,
                COUNT(*) FILTER (WHERE event_type = 'first_frame') AS first_frames,
                COUNT(*) FILTER (
                    WHERE event_type = 'buffer_start' AND payload->>'reason' = 'stall'
                ) AS stall_events,
                COUNT(*) FILTER (WHERE event_type = 'heartbeat') AS heartbeat_count,
                COALESCE(
                    SUM((payload->>'bitrate_kbps')::double precision)
                    FILTER (WHERE event_type = 'heartbeat'),
                    0.0
                ) AS heartbeat_bitrate_sum,
                COUNT(*) FILTER (
                    WHERE event_type = 'bitrate_change'
                      AND COALESCE((payload->>'from_kbps')::int, 0) > 0
                ) AS abr_switch_count,
                COUNT(*) FILTER (
                    WHERE event_type = 'error' AND (payload->>'fatal')::boolean = true
                ) AS fatal_error_count,
                COUNT(*) FILTER (
                    WHERE event_type = 'error' AND COALESCE((payload->>'fatal')::boolean, false) = false
                ) AS non_fatal_error_count,
                COALESCE(
                    SUM(EXTRACT(EPOCH FROM received_at) * 1000.0 - client_ts),
                    0.0
                ) AS ingest_lag_ms_sum
            FROM playback_events
            GROUP BY
                bucket, cdn, device_type, region, connection_type,
                player_version, video_id, os, browser
            WITH NO DATA;
            """
        )
        op.execute(
            """
            SELECT add_continuous_aggregate_policy(
                'metrics_1h',
                start_offset => INTERVAL '7 days',
                end_offset => INTERVAL '5 minutes',
                schedule_interval => INTERVAL '5 minutes',
                if_not_exists => TRUE
            );
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP MATERIALIZED VIEW IF EXISTS metrics_1h CASCADE;")
        op.execute("DROP MATERIALIZED VIEW IF EXISTS metrics_1m CASCADE;")
