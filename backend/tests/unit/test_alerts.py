"""Unit tests for alert hysteresis state machine, comparators, and fingerprints."""

import uuid

from app.services.alerts.evaluator import (
    advance_alert_state,
    build_fingerprint,
    check_breach,
)


def test_hysteresis_requires_consecutive_breaches_and_clears() -> None:
    # 1st breach -> stays pending
    s1 = advance_alert_state(
        current_state="pending",
        consecutive_breaches=0,
        consecutive_clears=0,
        is_breaching=True,
        for_evaluations=2,
        clear_evaluations=2,
    )
    assert s1.new_state == "pending"
    assert s1.consecutive_breaches == 1
    assert s1.transitioned_to_firing is False

    # 2nd consecutive breach -> transitions to firing
    s2 = advance_alert_state(
        current_state=s1.new_state,
        consecutive_breaches=s1.consecutive_breaches,
        consecutive_clears=s1.consecutive_clears,
        is_breaching=True,
        for_evaluations=2,
        clear_evaluations=2,
    )
    assert s2.new_state == "firing"
    assert s2.transitioned_to_firing is True

    # 1st clear -> stays firing
    s3 = advance_alert_state(
        current_state=s2.new_state,
        consecutive_breaches=s2.consecutive_breaches,
        consecutive_clears=s2.consecutive_clears,
        is_breaching=False,
        for_evaluations=2,
        clear_evaluations=2,
    )
    assert s3.new_state == "firing"
    assert s3.consecutive_clears == 1
    assert s3.transitioned_to_resolved is False

    # 2nd consecutive clear -> transitions to resolved
    s4 = advance_alert_state(
        current_state=s3.new_state,
        consecutive_breaches=s3.consecutive_breaches,
        consecutive_clears=s3.consecutive_clears,
        is_breaching=False,
        for_evaluations=2,
        clear_evaluations=2,
    )
    assert s4.new_state == "resolved"
    assert s4.transitioned_to_resolved is True


def test_comparators_and_fingerprint_dedup() -> None:
    assert check_breach(0.03, "gt", 0.02) is True
    assert check_breach(0.02, "gt", 0.02) is False
    assert check_breach(0.02, "gte", 0.02) is True
    assert check_breach(40.0, "lt", 50.0) is True
    assert check_breach(50.0, "lte", 50.0) is True

    rid = uuid.uuid4()
    fp1 = build_fingerprint(rid, {"cdn": "cdn-b", "region": "us-east"})
    fp2 = build_fingerprint(rid, {"region": "us-east", "cdn": "cdn-b"})
    assert fp1 == fp2
