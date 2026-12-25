from app.core.security import hash_password
from app.models.user import AccountStatus, User, UserRole
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_b2b_bulk_procurement_and_matching(client):
    _seed_two_farmer_listings(client)
    b_reg = register_user(client, full_name="FreshMart Retail", role="business", email="buy@freshmart.in")
    hb = {"Authorization": f"Bearer {b_reg.json()['access_token']}"}

    prof = client.patch(
        "/api/v1/business/profile",
        headers=hb,
        json={"business_name": "FreshMart Karnataka Pvt Ltd", "business_type": "retail_chain", "city": "Bengaluru"},
    )
    assert prof.status_code == 200
    assert prof.json()["business_name"] == "FreshMart Karnataka Pvt Ltd"

    demand = client.post(
        "/api/v1/business/demands",
        headers=hb,
        json={
            "product_name": "Ragi",
            "required_quantity": 80,
            "unit": "kg",
            "delivery_location": "Bengaluru",
            "urgency": "standard",
        },
    ).json()

    match = client.post(f"/api/v1/business/demands/{demand['id']}/match", headers=hb)
    assert match.status_code == 200
    assert match.json()["smart_match"]["is_fully_matched"] is True
    assert match.json()["smart_match"]["total_matched_quantity"] == 80.0


def test_consumer_premium_and_owner_config(client, db_session):
    c_reg = register_user(client, full_name="Sneha", role="consumer", email="sneha@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    plan = client.get("/api/v1/premium/plan", headers=hc).json()
    assert plan["annual_price_inr"] == 499.0
    assert plan["delivery_discount_pct"] == 10.0
    assert plan["delivery_discount_cap_inr"] == 50.0

    # Owner updates annual price to 599
    owner = User(
        full_name="Owner",
        email="owner_prem@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    o_tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner_prem@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    ho = {"Authorization": f"Bearer {o_tok}"}

    client.put("/api/v1/owner/settings/premium_annual_price_inr", headers=ho, json={"value": "599"})
    sub = client.post("/api/v1/premium/subscribe-sandbox", headers=hc)
    assert sub.status_code == 201
    assert sub.json()["annual_price"] == 599.0
    assert sub.json()["status"] == "active_sandbox"


def test_order_participant_reviews_only(client):
    l1, _, h1, _ = _seed_two_farmer_listings(client)
    c1 = register_user(client, full_name="Buyer 1", role="consumer", email="b1@home.in")
    c2 = register_user(client, full_name="Outsider", role="consumer", email="b2@home.in")
    hc1 = {"Authorization": f"Bearer {c1.json()['access_token']}"}
    hc2 = {"Authorization": f"Bearer {c2.json()['access_token']}"}

    client.post("/api/v1/consumer/cart", headers=hc1, json={"listing_id": l1["id"], "quantity": 5})
    order = client.post(
        "/api/v1/orders/checkout",
        headers=hc1,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    ).json()
    farmer_id = order["suborders"][0]["farmer_id"]

    # Review before completion is rejected (400)
    early_rev = client.post(
        "/api/v1/reviews",
        headers=hc1,
        json={"order_id": order["id"], "target_user_id": farmer_id, "rating": 5},
    )
    assert early_rev.status_code == 400

    # Complete the delivery via farmer accept + logistics delivered
    sub_id = order["suborders"][0]["id"]
    client.post(f"/api/v1/orders/farmer/suborders/{sub_id}/respond", headers=h1, json={"action": "accept"})
    lp = register_user(client, full_name="Driver Rev", role="logistics", email="drev@log.in")
    hlp = {"Authorization": f"Bearer {lp.json()['access_token']}"}
    delivery = client.post(f"/api/v1/logistics/jobs/{sub_id}/claim", headers=hlp, json={}).json()
    client.patch(f"/api/v1/logistics/deliveries/{delivery['id']}/stage", headers=hlp, json={"stage": "delivered"})

    # Outsider cannot review
    outsider_rev = client.post(
        "/api/v1/reviews",
        headers=hc2,
        json={"order_id": order["id"], "target_user_id": farmer_id, "rating": 5},
    )
    assert outsider_rev.status_code == 403

    # Participant can review after completion
    ok_rev = client.post(
        "/api/v1/reviews",
        headers=hc1,
        json={"order_id": order["id"], "target_user_id": farmer_id, "rating": 5, "comment": "Fresh produce!"},
    )
    assert ok_rev.status_code == 201

    rep = client.get(f"/api/v1/reviews/user/{farmer_id}").json()
    assert rep["average_rating"] == 5.0
    assert rep["review_count"] == 1
