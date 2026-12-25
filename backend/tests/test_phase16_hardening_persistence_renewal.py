import io
import pytest
from fastapi import HTTPException

from app.core.config import Settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.main import DEV_DEFAULT_SECRET_KEY, validate_production_security
from app.models.finance import FinancialLedgerEntry, LedgerEntryType
from app.models.product import ProductImage
from tests.test_phase1_auth_rbac import register_user


def test_production_secret_key_guard():
    with pytest.raises(RuntimeError):
        validate_production_security(
            Settings(APP_ENV="production", SECRET_KEY=DEV_DEFAULT_SECRET_KEY)
        )
    with pytest.raises(RuntimeError):
        validate_production_security(Settings(APP_ENV="production", SECRET_KEY="short"))

    # Strong production key succeeds
    validate_production_security(
        Settings(APP_ENV="production", SECRET_KEY="x" * 48)
    )


def test_auth_rate_limiter_blocks_excessive_requests():
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60, enabled=True)
    limiter.check("203.0.113.10")
    limiter.check("203.0.113.10")
    limiter.check("203.0.113.10")
    with pytest.raises(HTTPException) as exc:
        limiter.check("203.0.113.10")
    assert exc.value.status_code == 429
    # Different IP is unaffected
    limiter.check("203.0.113.11")


def test_product_image_persisted_in_database_and_served(client, db_session):
    f_reg = register_user(client, full_name="Farmer Image", role="farmer", email="fimg16@farm.in")
    hf = {"Authorization": f"Bearer {f_reg.json()['access_token']}"}

    # Minimal valid PNG header + bytes
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    up = client.post(
        "/api/v1/uploads/product-image",
        headers=hf,
        files={"file": ("tomato.png", io.BytesIO(png_bytes), "image/png")},
    )
    assert up.status_code == 201, up.text
    data = up.json()

    row = db_session.query(ProductImage).filter(ProductImage.filename == data["filename"]).first()
    assert row is not None
    assert row.content_type == "image/png"
    assert row.data == png_bytes

    served = client.get(data["url"])
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"
    assert served.content == png_bytes


def test_business_subscription_renewal_lifecycle(client, db_session):
    b_reg = register_user(client, full_name="Renew Foods", role="business", email="renew16@b2b.in")
    hb = {"Authorization": f"Bearer {b_reg.json()['access_token']}"}

    # Activate monthly
    sub = client.post(
        "/api/v1/business/subscription/subscribe-sandbox",
        headers=hb,
        json={"approved": True, "auto_renew": True, "billing_period": "monthly"},
    )
    assert sub.status_code == 201
    sub_id = sub.json()["id"]

    # Cancel
    cancel = client.post("/api/v1/business/subscription/cancel", headers=hb)
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"

    # Renewal requires explicit approval
    no_app = client.post(
        "/api/v1/business/subscription/renew-sandbox",
        headers=hb,
        json={"approved": False, "auto_renew": True, "billing_period": "annual"},
    )
    assert no_app.status_code == 400

    # Approved renewal reactivates as annual
    renew = client.post(
        "/api/v1/business/subscription/renew-sandbox",
        headers=hb,
        json={"approved": True, "auto_renew": True, "billing_period": "annual"},
    )
    assert renew.status_code == 200, renew.text
    rdata = renew.json()
    assert rdata["id"] == sub_id
    assert rdata["status"] == "active_sandbox"
    assert rdata["plan_name"] == "B2B Pro Annual"
    assert rdata["days_remaining"] >= 365

    ledger_entries = (
        db_session.query(FinancialLedgerEntry)
        .filter(
            FinancialLedgerEntry.reference_id == sub_id,
            FinancialLedgerEntry.entry_type == LedgerEntryType.SUBSCRIPTION_REVENUE.value,
        )
        .all()
    )
    assert len(ledger_entries) == 2
