from datetime import datetime, timedelta, timezone

from app.core.security import create_access_token, hash_password
from app.models.logistics import Delivery
from app.models.order import FarmerSuborder, ParentOrder, ParentOrderStatus, SuborderStatus
from app.models.revenue import PaymentRecord
from app.models.user import User, UserRole
from app.services.monitoring import (
    clear_monitoring_buffers_for_test,
    collect_business_health_signals,
    scrub_sensitive_data,
)


def _make_user(db_session, *, email: str, role: str, name: str = "Test User") -> User:
    u = User(
        full_name=name,
        email=email,
        phone=None,
        password_hash=hash_password("Pass1234!"),
        role=role,
        status="active",
        state="Karnataka",
    )
    db_session.add(u)
    db_session.commit()
    db_session.refresh(u)
    return u


def test_scrub_sensitive_data_removes_secrets_and_pii():
    raw = "Auth failed for user@example.com phone=+919876543210 token=abc.def.ghi password=MySecret123 Bearer xyz999"
    cleaned = scrub_sensitive_data(raw)
    assert "user@example.com" not in cleaned
    assert "9876543210" not in cleaned
    assert "abc.def.ghi" not in cleaned
    assert "MySecret123" not in cleaned
    assert "xyz999" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned
    assert "[REDACTED_PHONE]" in cleaned
    assert "[REDACTED]" in cleaned


def test_health_and_readiness_endpoints(client):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    r = client.get("/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"
    assert "metrics" in body


def test_client_error_reporting_and_owner_operations_rbac(client, db_session):
    clear_monitoring_buffers_for_test()
    consumer = _make_user(db_session, email="cons-mon@krishiconnect.in", role=UserRole.CONSUMER.value)
    owner = _make_user(db_session, email="owner-mon@krishiconnect.in", role=UserRole.OWNER.value)

    cons_token = create_access_token(consumer.id, consumer.role)
    owner_token = create_access_token(owner.id, owner.role)

    # Report a client crash containing sensitive strings; verify scrubbing
    resp = client.post(
        "/api/v1/monitoring/client-error",
        json={
            "message": "Crash for buyer@test.in token=secret-jwt-123",
            "screen": "checkout",
            "platform": "android",
            "app_version": "1.0.0",
        },
    )
    assert resp.status_code == 202
    assert resp.json()["accepted"] is True

    # Non-owner must be blocked from owner operations dashboard
    forbidden = client.get(
        "/api/v1/owner/operations/overview",
        headers={"Authorization": f"Bearer {cons_token}"},
    )
    assert forbidden.status_code == 403

    # Owner can view operations overview and trigger test alert
    ok = client.get(
        "/api/v1/owner/operations/overview",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["service_health"]["api_status"] == "healthy"
    assert len(data["recent_client_errors"]) == 1
    assert "buyer@test.in" not in data["recent_client_errors"][0]["message"]
    assert "secret-jwt-123" not in data["recent_client_errors"][0]["message"]

    alert_res = client.post(
        "/api/v1/owner/operations/test-alert",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "severity": "warning",
            "title": "Test Alert",
            "message": "Verify alert pipeline without PII phone +919988776655",
        },
    )
    assert alert_res.status_code == 200
    alert_body = alert_res.json()
    assert alert_body["provider"] == "sandbox"
    assert "9988776655" not in alert_body["message"]


def test_business_health_signals_detect_failed_and_stuck_records(db_session):
    buyer = _make_user(db_session, email="b-sig@krishiconnect.in", role=UserRole.CONSUMER.value)
    farmer = _make_user(db_session, email="f-sig@krishiconnect.in", role=UserRole.FARMER.value)
    partner = _make_user(db_session, email="l-sig@krishiconnect.in", role=UserRole.LOGISTICS.value)

    order = ParentOrder(
        order_number="KC-MON-001",
        buyer_id=buyer.id,
        buyer_role="consumer",
        delivery_address="Bengaluru",
        items_subtotal=500.0,
        delivery_total=50.0,
        grand_total=550.0,
        status=ParentOrderStatus.IN_PROGRESS.value,
        idempotency_key="idem-mon-001",
    )
    db_session.add(order)
    db_session.flush()

    sub = FarmerSuborder(
        suborder_number="KC-MON-001-S1",
        parent_order_id=order.id,
        farmer_id=farmer.id,
        pickup_location="Mandya",
        items_subtotal=500.0,
        delivery_fee=50.0,
        suborder_total=550.0,
        status=SuborderStatus.IN_TRANSIT.value,
    )
    db_session.add(sub)
    db_session.flush()

    delivery = Delivery(
        suborder_id=sub.id,
        partner_id=partner.id,
        pickup_location="Mandya",
        dropoff_location="Bengaluru",
        estimated_distance_km=95.0,
        estimated_cost=50.0,
        partner_earnings=42.5,
        stage="failed",
        updated_at=datetime.now(timezone.utc) - timedelta(hours=72),
    )
    db_session.add(delivery)

    payment = PaymentRecord(
        order_id=order.id,
        user_id=buyer.id,
        purpose="order_checkout",
        provider="sandbox",
        provider_reference="pay_fail_001",
        amount=550.0,
        status="failed",
    )
    db_session.add(payment)
    db_session.commit()

    signals = collect_business_health_signals(db_session)
    assert signals["failed_deliveries"] == 1
    assert signals["failed_payments"] == 1
    assert len(signals["anomalies"]) >= 2
