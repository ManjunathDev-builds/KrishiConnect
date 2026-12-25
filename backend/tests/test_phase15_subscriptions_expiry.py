from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.core.security import hash_password
from app.models.finance import BusinessSubscription
from app.models.user import AccountStatus, BusinessProfile, User, UserRole
from app.services.finance import calculate_subscription_expiry
from tests.test_phase1_auth_rbac import register_user


def _create_owner_headers(client, db_session):
    owner = User(
        full_name="Platform Owner",
        email="owner15@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner15@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_calendar_month_and_calendar_year_expiry_calculation():
    # Jan 31 + 1 calendar month -> Feb 28 (non-leap year)
    jan31 = datetime(2026, 1, 31, 10, 30, tzinfo=timezone.utc)
    assert calculate_subscription_expiry(jan31, "monthly") == datetime(2026, 2, 28, 10, 30, tzinfo=timezone.utc)

    # Dec 25 2026 + 1 calendar month -> Jan 25 2027
    dec25 = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    assert calculate_subscription_expiry(dec25, "monthly") == datetime(2027, 1, 25, 12, 0, tzinfo=timezone.utc)

    # Leap day Feb 29 2024 + 1 calendar year -> Feb 28 2025
    feb29 = datetime(2024, 2, 29, 9, 0, tzinfo=timezone.utc)
    assert calculate_subscription_expiry(feb29, "annual") == datetime(2025, 2, 28, 9, 0, tzinfo=timezone.utc)


def test_owner_business_subscriptions_monthly_annual_expired_cancelled_and_missing_dates(client, db_session):
    ho = _create_owner_headers(client, db_session)

    # 1. Monthly active subscription via API
    b1 = register_user(client, full_name="Kaveri Foods", role="business", email="kaveri15@b2b.in")
    hb1 = {"Authorization": f"Bearer {b1.json()['access_token']}"}
    b1_id = b1.json()["user"]["id"]
    db_session.query(BusinessProfile).filter(BusinessProfile.user_id == b1_id).update(
        {"business_name": "Kaveri Agro Foods Pvt Ltd"}
    )
    db_session.commit()

    monthly_res = client.post(
        "/api/v1/business/subscription/subscribe-sandbox",
        headers=hb1,
        json={"approved": True, "auto_renew": True, "billing_period": "monthly"},
    )
    assert monthly_res.status_code == 201, monthly_res.text
    monthly_data = monthly_res.json()
    assert monthly_data["plan_name"] == "B2B Pro Monthly"
    assert monthly_data["started_at"] is not None
    assert monthly_data["expires_at"] is not None
    assert monthly_data["days_remaining"] >= 28
    assert monthly_data["requires_review"] is False

    # 2. Annual active subscription via API
    b2 = register_user(client, full_name="Sahyadri Mart", role="business", email="sahyadri15@b2b.in")
    hb2 = {"Authorization": f"Bearer {b2.json()['access_token']}"}
    annual_res = client.post(
        "/api/v1/business/subscription/subscribe-sandbox",
        headers=hb2,
        json={"approved": True, "auto_renew": False, "billing_period": "annual"},
    )
    assert annual_res.status_code == 201, annual_res.text
    annual_data = annual_res.json()
    assert annual_data["plan_name"] == "B2B Pro Annual"
    assert annual_data["days_remaining"] >= 365
    assert annual_data["requires_review"] is False

    # 3. Expired, Cancelled, Pending, and Missing-Date records
    b3 = register_user(client, full_name="Expired Co", role="business", email="expired15@b2b.in")
    b4 = register_user(client, full_name="Missing Date Co", role="business", email="missing15@b2b.in")
    b5 = register_user(client, full_name="Pending Co", role="business", email="pending15@b2b.in")

    now = datetime.now(timezone.utc)
    db_session.add(
        BusinessSubscription(
            user_id=b3.json()["user"]["id"],
            plan_name="B2B Pro Monthly",
            monthly_price_inr=Decimal("499.00"),
            status="active_sandbox",
            auto_renew=False,
            started_at=now - timedelta(days=45),
            expires_at=now - timedelta(days=15),
        )
    )
    db_session.add(
        BusinessSubscription(
            user_id=b4.json()["user"]["id"],
            plan_name="B2B Pro Monthly",
            monthly_price_inr=Decimal("499.00"),
            status="active_sandbox",
            auto_renew=True,
            started_at=now - timedelta(days=10),
            expires_at=None,  # Legacy missing expiry date — must NOT be invented
        )
    )
    db_session.add(
        BusinessSubscription(
            user_id=b5.json()["user"]["id"],
            plan_name="B2B Pro Monthly",
            monthly_price_inr=Decimal("499.00"),
            status="pending",
            auto_renew=True,
            started_at=None,
            expires_at=None,
        )
    )
    db_session.commit()

    # Cancel annual subscription to verify cancelled handling
    cancel_res = client.post("/api/v1/business/subscription/cancel", headers=hb2)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    # Owner lists all business subscriptions
    list_res = client.get("/api/v1/owner/business-subscriptions", headers=ho)
    assert list_res.status_code == 200, list_res.text
    by_email = {row["business_email"]: row for row in list_res.json()}

    assert by_email["kaveri15@b2b.in"]["business_name"] == "Kaveri Agro Foods Pvt Ltd"
    assert by_email["kaveri15@b2b.in"]["status"] == "active_sandbox"
    assert by_email["kaveri15@b2b.in"]["days_remaining"] >= 28
    assert by_email["kaveri15@b2b.in"]["requires_review"] is False

    assert by_email["sahyadri15@b2b.in"]["status"] == "cancelled"
    assert by_email["sahyadri15@b2b.in"]["days_remaining"] == 0

    assert by_email["expired15@b2b.in"]["status"] == "expired"
    assert by_email["expired15@b2b.in"]["days_remaining"] == 0

    # Missing-date record must NOT invent an expiry date and MUST be flagged for review
    assert by_email["missing15@b2b.in"]["expires_at"] is None
    assert by_email["missing15@b2b.in"]["days_remaining"] is None
    assert by_email["missing15@b2b.in"]["requires_review"] is True

    assert by_email["pending15@b2b.in"]["status"] == "pending"
    assert by_email["pending15@b2b.in"]["requires_review"] is True

    # Non-owner blocked
    assert client.get("/api/v1/owner/business-subscriptions", headers=hb1).status_code == 403
