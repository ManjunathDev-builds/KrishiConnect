from app.core.security import hash_password
from app.models.user import AccountStatus, User, UserRole
from app.services.distance import estimate_delivery_cost
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def _create_owner_headers(client, db_session):
    owner = User(
        full_name="Owner 19",
        email="owner19@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner19@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_vehicle_type_and_handling_pricing():
    std_cost = estimate_delivery_cost(50.0, 20.0, "standard")
    ref_cost = estimate_delivery_cost(50.0, 20.0, "standard", vehicle_type="refrigerated_van", handling_fee=15.0)
    assert ref_cost > std_cost


def test_logistics_capacity_availability_duplicate_and_failed_reassignment(client, db_session):
    ho = _create_owner_headers(client, db_session)
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)

    c_reg = register_user(client, full_name="Buyer 19", role="consumer", email="buyer19@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    d1_reg = register_user(client, full_name="Driver One", role="logistics", email="d1_19@fleet.in")
    hd1 = {"Authorization": f"Bearer {d1_reg.json()['access_token']}"}
    d2_reg = register_user(client, full_name="Driver Two", role="logistics", email="d2_19@fleet.in")
    hd2 = {"Authorization": f"Bearer {d2_reg.json()['access_token']}"}

    small_v = client.post(
        "/api/v1/logistics/vehicles",
        headers=hd1,
        json={"vehicle_type": "two_wheeler", "registration_number": "KA-01-TW-1111", "capacity_kg": 10},
    ).json()
    big_v = client.post(
        "/api/v1/logistics/vehicles",
        headers=hd1,
        json={"vehicle_type": "mini_truck", "registration_number": "KA-01-MT-2222", "capacity_kg": 500},
    ).json()

    # Consumer orders 20 kg
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 20})
    order = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    ).json()
    sub_id = order["suborders"][0]["id"]
    client.post(f"/api/v1/orders/farmer/suborders/{sub_id}/respond", headers=h1, json={"action": "accept"})

    # Paused availability prevents claiming
    assert client.patch("/api/v1/logistics/availability", headers=hd1, json={"is_available": False}).status_code == 200
    assert (
        client.post(
            f"/api/v1/logistics/jobs/{sub_id}/claim",
            headers=hd1,
            json={"vehicle_id": big_v["id"]},
        ).status_code
        == 400
    )
    client.patch("/api/v1/logistics/availability", headers=hd1, json={"is_available": True})

    # Insufficient vehicle capacity rejected (409)
    cap_fail = client.post(
        f"/api/v1/logistics/jobs/{sub_id}/claim",
        headers=hd1,
        json={"vehicle_id": small_v["id"]},
    )
    assert cap_fail.status_code == 409

    # Valid claim succeeds and marks simulated tracking explicitly
    claim = client.post(
        f"/api/v1/logistics/jobs/{sub_id}/claim",
        headers=hd1,
        json={"vehicle_id": big_v["id"], "delivery_mode": "direct"},
    )
    assert claim.status_code == 201
    delivery = claim.json()
    assert delivery["is_live_tracking"] is False
    assert "simulated" in delivery["tracking_note"].lower()

    # Duplicate claim by Driver 2 rejected (409)
    dup = client.post(f"/api/v1/logistics/jobs/{sub_id}/claim", headers=hd2, json={})
    assert dup.status_code == 409

    # Driver 1 marks delivery failed -> buyer notified -> Owner releases for reassignment
    failed = client.patch(
        f"/api/v1/logistics/deliveries/{delivery['id']}/stage",
        headers=hd1,
        json={"stage": "failed", "proof_note": "Road blocked due to heavy rain"},
    )
    assert failed.status_code == 200
    assert failed.json()["stage"] == "failed"

    notes = client.get("/api/v1/orders/notifications", headers=hc).json()
    assert any("Delivery Failed" in n["title"] for n in notes)

    # Non-owner cannot release; Owner can release
    assert (
        client.post(f"/api/v1/logistics/deliveries/{delivery['id']}/release-for-reassignment", headers=hd2).status_code
        == 403
    )
    rel = client.post(f"/api/v1/logistics/deliveries/{delivery['id']}/release-for-reassignment", headers=ho)
    assert rel.status_code == 200

    # Driver 2 claims and completes delivery
    reclaim = client.post(f"/api/v1/logistics/jobs/{sub_id}/claim", headers=hd2, json={})
    assert reclaim.status_code == 201
    done = client.patch(
        f"/api/v1/logistics/deliveries/{reclaim.json()['id']}/stage",
        headers=hd2,
        json={"stage": "delivered", "proof_note": "Delivered cleanly"},
    )
    assert done.status_code == 200
    assert done.json()["stage"] == "delivered"
