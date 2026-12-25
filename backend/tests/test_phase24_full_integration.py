import io

from app.core.security import hash_password
from app.models.user import AccountStatus, User, UserRole
from tests.test_phase1_auth_rbac import register_user


def _create_owner_headers(client, db_session):
    owner = User(
        full_name="Owner 24",
        email="owner24@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner24@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_complete_cross_module_lifecycle_integration(client, db_session):
    ho = _create_owner_headers(client, db_session)
    f_reg = register_user(client, full_name="Farmer Integrated", role="farmer", email="f24@farm.in")
    hf = {"Authorization": f"Bearer {f_reg.json()['access_token']}"}
    farmer_id = f_reg.json()["user"]["id"]

    c_reg = register_user(client, full_name="Consumer Integrated", role="consumer", email="c24@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    d_reg = register_user(client, full_name="Driver Integrated", role="logistics", email="d24@fleet.in")
    hd = {"Authorization": f"Bearer {d_reg.json()['access_token']}"}

    # 1. Farmer uploads DB-persisted image, creates listing, requests FarmTrust
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    up = client.post(
        "/api/v1/uploads/product-image",
        headers=hf,
        files={"file": ("ragi.png", io.BytesIO(png_bytes), "image/png")},
    ).json()

    cats = client.get("/api/v1/categories").json()
    grain_id = next(c["id"] for c in cats if c["slug"] == "grains")
    listing = client.post(
        "/api/v1/farmer/listings",
        headers=hf,
        json={
            "category_id": grain_id,
            "product_name": "Integrated Ragi",
            "available_quantity": 50,
            "unit": "kg",
            "asking_price": 50.0,
            "quality_grade": "organic",
            "farm_location": "Mandya",
            "pickup_location": "Mandya",
            "photo_urls": [up["url"]],
        },
    ).json()

    ft = client.post(
        "/api/v1/farmtrust/requests",
        headers=hf,
        json={"listing_id": listing["id"], "farmer_notes": "Clean harvest"},
    ).json()
    client.patch(
        f"/api/v1/farmtrust/{ft['id']}/inspect",
        headers=ho,
        json={"status": "verified", "quality_score": 95},
    )

    # Marketplace reflects verified FarmTrust status
    mkt = client.get("/api/v1/marketplace/listings?verified_only=true").json()
    assert any(m["id"] == listing["id"] and m["verification_status"] == "verified" for m in mkt)

    # 2. Consumer posts demand -> Smart Match -> Confirm to Cart -> Checkout
    demand = client.post(
        "/api/v1/consumer/demands",
        headers=hc,
        json={
            "product_name": "Integrated Ragi",
            "required_quantity": 20,
            "unit": "kg",
            "delivery_location": "Bengaluru",
        },
    ).json()
    match = client.post(f"/api/v1/matching/demands/{demand['id']}/run", headers=hc).json()
    assert match["smart_match"]["is_fully_matched"] is True

    client.post(
        "/api/v1/matching/confirm-to-cart",
        headers=hc,
        json={
            "demand_id": demand["id"],
            "accept_split_delivery": True,
            "items": [{"listing_id": listing["id"], "quantity": 20}],
        },
    )
    order = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={
            "delivery_address": "Bengaluru",
            "delivery_mode": "shared",
            "accept_split_delivery": True,
            "idempotency_key": "int-24-001",
        },
    ).json()
    sub_id = order["suborders"][0]["id"]

    # 3. Farmer accepts -> Logistics claims & delivers -> Commission & Ledger settled
    client.post(f"/api/v1/orders/farmer/suborders/{sub_id}/respond", headers=hf, json={"action": "accept"})
    del_id = client.post(f"/api/v1/logistics/jobs/{sub_id}/claim", headers=hd, json={}).json()["id"]
    client.patch(f"/api/v1/logistics/deliveries/{del_id}/stage", headers=hd, json={"stage": "delivered"})

    # 4. Consumer submits review -> Farmer analytics, reputation, & Owner financials all align
    client.post(
        "/api/v1/reviews",
        headers=hc,
        json={"order_id": order["id"], "target_user_id": farmer_id, "rating": 5, "comment": "Top quality"},
    )

    fa = client.get("/api/v1/analytics/farmer", headers=hf).json()
    assert fa["gross_sales_inr"] == 1000.0
    assert fa["commission_deducted_inr"] == 30.0
    assert fa["net_earnings_inr"] == 970.0
    assert fa["average_rating"] == 5.0

    owner_fin = client.get("/api/v1/owner/financials/summary", headers=ho).json()
    assert owner_fin["total_gmv_inr"] == 1000.0
    assert owner_fin["net_commission_revenue_inr"] == 30.0
