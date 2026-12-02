"""Alert rule evaluation engine with min-sample guard, hysteresis, and webhooks."""

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert, AlertRule
from app.schemas.alerts import AlertPreviewBreach, AlertPreviewResponse, AlertRuleCreate
from app.schemas.query import ALLOWED_DIMENSIONS
from app.services.metrics.query_service import METRIC_SQL_EXPRESSIONS

logger = logging.getLogger(__name__)


def check_breach(value: float, comparator: str, threshold: float) -> bool:
    """Evaluate comparator against threshold."""
    if comparator == "gt":
        return value > threshold
    if comparator == "gte":
        return value >= threshold
    if comparator == "lt":
        return value < threshold
    if comparator == "lte":
        return value <= threshold
    return False


def build_fingerprint(rule_id: uuid.UUID, scope: dict[str, str]) -> str:
    """Build deterministic dedup fingerprint from rule_id and scope."""
    return f"{rule_id}:{json.dumps(scope, sort_keys=True)}"


@dataclass
class AlertStateTransition:
    """Result of advancing an alert's hysteresis state machine."""

    new_state: str
    consecutive_breaches: int
    consecutive_clears: int
    transitioned_to_firing: bool = False
    transitioned_to_resolved: bool = False


def advance_alert_state(
    *,
    current_state: str,
    consecutive_breaches: int,
    consecutive_clears: int,
    is_breaching: bool,
    for_evaluations: int,
    clear_evaluations: int,
) -> AlertStateTransition:
    """Advance alert state machine with hysteresis."""
    if is_breaching:
        breaches = consecutive_breaches + 1
        clears = 0
        if current_state == "pending" and breaches >= for_evaluations:
            return AlertStateTransition(
                new_state="firing",
                consecutive_breaches=breaches,
                consecutive_clears=0,
                transitioned_to_firing=True,
            )
        return AlertStateTransition(
            new_state=current_state,
            consecutive_breaches=breaches,
            consecutive_clears=0,
        )

    # Not breaching
    clears = consecutive_clears + 1
    if current_state in ("firing", "acknowledged") and clears >= clear_evaluations:
        return AlertStateTransition(
            new_state="resolved",
            consecutive_breaches=0,
            consecutive_clears=clears,
            transitioned_to_resolved=True,
        )
    if current_state == "pending" and clears >= clear_evaluations:
        return AlertStateTransition(
            new_state="resolved",
            consecutive_breaches=0,
            consecutive_clears=clears,
        )
    return AlertStateTransition(
        new_state=current_state,
        consecutive_breaches=0,
        consecutive_clears=clears,
    )


async def _evaluate_rule_values(
    db: AsyncSession,
    metric: str,
    window_minutes: int,
    group_by: str | None,
    now: datetime,
) -> list[tuple[dict[str, str], float, int]]:
    """Query current metric values grouped by optional dimension."""
    if group_by and group_by not in ALLOWED_DIMENSIONS:
        return []

    win_start = now - timedelta(minutes=window_minutes)
    grp_select = f"s.{group_by}::text AS grp" if group_by else "'all' AS grp"
    grp_clause = f"GROUP BY s.{group_by}" if group_by else ""

    if metric == "avg_bitrate_drop_pct":
        base_end = win_start
        base_start = base_end - timedelta(hours=1)
        sql = text(
            f"""
            WITH curr AS (
                SELECT {grp_select},
                       SUM(s.bitrate_weighted_sum)::double precision /
                           NULLIF(SUM(s.bitrate_duration_ms), 0) AS br,
                       COUNT(*)::int AS cnt
                FROM sessions s
                WHERE s.last_event_at >= :win_start AND s.last_event_at <= :now
                {grp_clause}
            ),
            base AS (
                SELECT {grp_select},
                       SUM(s.bitrate_weighted_sum)::double precision /
                           NULLIF(SUM(s.bitrate_duration_ms), 0) AS br
                FROM sessions s
                WHERE s.last_event_at >= :base_start AND s.last_event_at < :base_end
                {grp_clause}
            )
            SELECT c.grp,
                   CASE WHEN b.br > 0 AND c.br IS NOT NULL
                        THEN ((b.br - c.br) / b.br) * 100.0
                        ELSE 0.0 END AS drop_pct,
                   c.cnt
            FROM curr c
            LEFT JOIN base b ON b.grp = c.grp
            """
        )
        rows = (
            await db.execute(
                sql,
                {
                    "win_start": win_start,
                    "now": now,
                    "base_start": base_start,
                    "base_end": base_end,
                },
            )
        ).fetchall()
    else:
        expr = METRIC_SQL_EXPRESSIONS.get(metric)
        if not expr:
            return []
        sql = text(
            f"""
            SELECT {grp_select}, {expr} AS val, COUNT(*)::int AS cnt
            FROM sessions s
            WHERE s.last_event_at >= :win_start AND s.last_event_at <= :now
            {grp_clause}
            """
        )
        rows = (await db.execute(sql, {"win_start": win_start, "now": now})).fetchall()

    results: list[tuple[dict[str, str], float, int]] = []
    for r in rows:
        if r[1] is None:
            continue
        scope = {group_by: str(r[0])} if group_by else {}
        results.append((scope, float(r[1]), int(r[2])))
    return results


async def _send_webhook(
    webhook_url: str,
    rule: AlertRule,
    alert: Alert,
    event_status: str,
) -> None:
    """Send Slack/Discord-compatible JSON webhook with deep link."""
    qs = urlencode(alert.scope)
    deep_link = f"http://localhost:5173/explore?{qs}" if qs else "http://localhost:5173/explore"
    text_msg = (
        f"[{rule.severity.upper()}] {rule.name} ({event_status}) — "
        f"value={alert.value:.4f}, threshold={alert.threshold:.4f}, "
        f"scope={json.dumps(alert.scope)} | {deep_link}"
    )
    payload = {
        "text": text_msg,
        "content": text_msg,
        "alert_id": str(alert.id),
        "rule_name": rule.name,
        "severity": rule.severity,
        "state": alert.state,
        "scope": alert.scope,
        "value": alert.value,
        "threshold": alert.threshold,
        "dashboard_url": deep_link,
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(webhook_url, json=payload)
    except Exception:
        logger.warning("Failed to deliver alert webhook to %s", webhook_url)


async def evaluate_all_rules(db: AsyncSession, now: datetime | None = None) -> int:
    """Evaluate all enabled alert rules and persist state transitions."""
    ref_now = now or datetime.now(UTC)
    rules_res = await db.execute(select(AlertRule).where(AlertRule.enabled.is_(True)))
    rules = list(rules_res.scalars().all())
    transitions = 0

    for rule in rules:
        samples = await _evaluate_rule_values(
            db, rule.metric, rule.window_minutes, rule.group_by, ref_now
        )
        seen_fingerprints: set[str] = set()

        for scope, value, session_count in samples:
            if session_count < rule.min_sessions:
                continue
            fp = build_fingerprint(rule.id, scope)
            seen_fingerprints.add(fp)
            breaching = check_breach(value, rule.comparator, rule.threshold)

            existing_res = await db.execute(
                select(Alert)
                .where(Alert.fingerprint == fp, Alert.state != "resolved")
                .order_by(Alert.started_at.desc())
                .limit(1)
            )
            existing = existing_res.scalar_one_or_none()

            if existing is None:
                if breaching:
                    initial_state = "firing" if rule.for_evaluations <= 1 else "pending"
                    alert = Alert(
                        id=uuid.uuid4(),
                        rule_id=rule.id,
                        fingerprint=fp,
                        scope=scope,
                        state=initial_state,
                        value=value,
                        threshold=rule.threshold,
                        consecutive_breaches=1,
                        consecutive_clears=0,
                        started_at=ref_now,
                        updated_at=ref_now,
                    )
                    db.add(alert)
                    transitions += 1
                    if initial_state == "firing" and rule.notify_webhook_url:
                        await _send_webhook(rule.notify_webhook_url, rule, alert, "FIRING")
            else:
                step = advance_alert_state(
                    current_state=existing.state,
                    consecutive_breaches=existing.consecutive_breaches,
                    consecutive_clears=existing.consecutive_clears,
                    is_breaching=breaching,
                    for_evaluations=rule.for_evaluations,
                    clear_evaluations=rule.clear_evaluations,
                )
                existing.value = value
                existing.state = step.new_state
                existing.consecutive_breaches = step.consecutive_breaches
                existing.consecutive_clears = step.consecutive_clears
                existing.updated_at = ref_now
                if step.new_state == "resolved":
                    existing.resolved_at = ref_now
                if step.transitioned_to_firing or step.transitioned_to_resolved:
                    transitions += 1
                    if rule.notify_webhook_url:
                        tag = "FIRING" if step.transitioned_to_firing else "RESOLVED"
                        await _send_webhook(rule.notify_webhook_url, rule, existing, tag)

        # Also clear any open alerts for scopes no longer present in the window
        open_res = await db.execute(
            select(Alert).where(Alert.rule_id == rule.id, Alert.state != "resolved")
        )
        for open_alert in open_res.scalars().all():
            if open_alert.fingerprint not in seen_fingerprints:
                step = advance_alert_state(
                    current_state=open_alert.state,
                    consecutive_breaches=open_alert.consecutive_breaches,
                    consecutive_clears=open_alert.consecutive_clears,
                    is_breaching=False,
                    for_evaluations=rule.for_evaluations,
                    clear_evaluations=rule.clear_evaluations,
                )
                open_alert.state = step.new_state
                open_alert.consecutive_breaches = step.consecutive_breaches
                open_alert.consecutive_clears = step.consecutive_clears
                open_alert.updated_at = ref_now
                if step.new_state == "resolved":
                    open_alert.resolved_at = ref_now
                    transitions += 1

    await db.commit()
    return transitions


async def preview_rule_24h(db: AsyncSession, rule: AlertRuleCreate) -> AlertPreviewResponse:
    """Simulate whether a candidate rule would have fired in the last 24 hours."""
    now = datetime.now(UTC)
    since = now - timedelta(hours=24)
    if rule.group_by and rule.group_by not in ALLOWED_DIMENSIONS:
        return AlertPreviewResponse(would_fire_count=0, breaches=[])

    expr = METRIC_SQL_EXPRESSIONS.get(rule.metric)
    if not expr:
        return AlertPreviewResponse(would_fire_count=0, breaches=[])

    grp_col = f"s.{rule.group_by}::text" if rule.group_by else "'all'"
    grp_clause = f", s.{rule.group_by}" if rule.group_by else ""
    sql = text(
        f"""
        SELECT time_bucket('5 minutes', s.started_at) AS bucket,
               {grp_col} AS grp,
               {expr} AS val,
               COUNT(*)::int AS cnt
        FROM sessions s
        WHERE s.started_at >= :since AND s.started_at <= :now
        GROUP BY bucket {grp_clause}
        ORDER BY bucket DESC
        """
    )
    rows = (await db.execute(sql, {"since": since, "now": now})).fetchall()
    breaches: list[AlertPreviewBreach] = []
    for r in rows:
        if r[2] is None or int(r[3]) < rule.min_sessions:
            continue
        val = float(r[2])
        if check_breach(val, rule.comparator, rule.threshold):
            scope = {rule.group_by: str(r[1])} if rule.group_by else {}
            breaches.append(
                AlertPreviewBreach(ts=r[0], scope=scope, value=round(val, 4), sessions=int(r[3]))
            )
    return AlertPreviewResponse(would_fire_count=len(breaches), breaches=breaches[:50])
