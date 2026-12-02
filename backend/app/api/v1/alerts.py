"""Alert rules CRUD, alert history, ack/resolve, and 24h preview endpoints."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import verify_admin_token
from app.db.session import get_db
from app.models.alert import Alert, AlertRule
from app.schemas.alerts import (
    AlertAckRequest,
    AlertOut,
    AlertPreviewResponse,
    AlertResolveRequest,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
)
from app.services.alerts.evaluator import preview_rule_24h

router = APIRouter(prefix="/v1/alerts", tags=["alerts"])


@router.get("/rules", response_model=list[AlertRuleOut])
async def list_rules(db: AsyncSession = Depends(get_db)) -> list[AlertRuleOut]:  # noqa: B008
    res = await db.execute(select(AlertRule).order_by(AlertRule.created_at.asc()))
    return [AlertRuleOut.model_validate(r, from_attributes=True) for r in res.scalars().all()]


@router.post(
    "/rules",
    response_model=AlertRuleOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_admin_token)],
)
async def create_rule(
    body: AlertRuleCreate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> AlertRuleOut:
    now = datetime.now(UTC)
    rule = AlertRule(
        id=uuid.uuid4(),
        **body.model_dump(),
        created_at=now,
        updated_at=now,
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return AlertRuleOut.model_validate(rule, from_attributes=True)


@router.put(
    "/rules/{rule_id}",
    response_model=AlertRuleOut,
    dependencies=[Depends(verify_admin_token)],
)
async def update_rule(
    rule_id: uuid.UUID,
    body: AlertRuleUpdate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> AlertRuleOut:
    rule = await db.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
    for key, val in body.model_dump(exclude_unset=True).items():
        setattr(rule, key, val)
    rule.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(rule)
    return AlertRuleOut.model_validate(rule, from_attributes=True)


@router.delete(
    "/rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(verify_admin_token)],
)
async def delete_rule(
    rule_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> None:
    rule = await db.get(AlertRule, rule_id)
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found")
    await db.delete(rule)
    await db.commit()


@router.post("/rules/preview", response_model=AlertPreviewResponse)
async def preview_rule(
    body: AlertRuleCreate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> AlertPreviewResponse:
    return await preview_rule_24h(db, body)


@router.get("", response_model=list[AlertOut])
async def list_alerts(
    state: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[AlertOut]:
    stmt = (
        select(Alert, AlertRule.name, AlertRule.severity, AlertRule.metric)
        .join(AlertRule, AlertRule.id == Alert.rule_id)
        .order_by(Alert.started_at.desc())
        .limit(200)
    )
    if state:
        stmt = stmt.where(Alert.state == state)
    rows = (await db.execute(stmt)).all()
    out: list[AlertOut] = []
    for alert, rule_name, severity, metric in rows:
        item = AlertOut.model_validate(alert, from_attributes=True)
        item.rule_name = rule_name
        item.severity = severity
        item.metric = metric
        out.append(item)
    return out


@router.post(
    "/{alert_id}/ack",
    response_model=AlertOut,
    dependencies=[Depends(verify_admin_token)],
)
async def ack_alert(
    alert_id: uuid.UUID,
    body: AlertAckRequest,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> AlertOut:
    alert = await db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    now = datetime.now(UTC)
    alert.state = "acknowledged"
    alert.acknowledged_by = body.acknowledged_by
    alert.acknowledged_at = now
    if body.notes:
        alert.notes = body.notes
    alert.updated_at = now
    await db.commit()
    await db.refresh(alert)
    return AlertOut.model_validate(alert, from_attributes=True)


@router.post(
    "/{alert_id}/resolve",
    response_model=AlertOut,
    dependencies=[Depends(verify_admin_token)],
)
async def resolve_alert(
    alert_id: uuid.UUID,
    body: AlertResolveRequest,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> AlertOut:
    alert = await db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    now = datetime.now(UTC)
    alert.state = "resolved"
    alert.resolved_at = now
    if body.notes:
        alert.notes = body.notes
    alert.updated_at = now
    await db.commit()
    await db.refresh(alert)
    return AlertOut.model_validate(alert, from_attributes=True)
