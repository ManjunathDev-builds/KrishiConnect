from app.core.security import hash_password
from app.models.user import AccountStatus, User, UserRole
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_collection_centres_and_owner_only_creation(client, db_session):
    lp = register_user(client, full_name="Ravi Transport", role="logistics", email="ravi@log.in")
    lp_headers = {"Authorization": f"Bearer {lp.json()['access_token']}"}

    centres = client.get("/api/v1/logistics/centres", headers=lp_headers)
    assert centres.status_code == 200
    assert len(centres.json()) >= 4

    # Logistics partner cannot create collection centre
    denied = client.post(
        "/api/v1/logistics/centres",
        headers=lp_headers,
        json={
            "name": "Tumakuru Centre",
            "village_or_town": "Tumakuru",
            "district": "Tumakuru",
            "storage_capacity_kg": 4000,
        },
    )
    assert denied.status_code == 403

    # Owner can create collection centre
    owner = User(
        full_name="Owner",
        email="owner_log@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    o_tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner_log@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    o_headers = {"Authorization": f"Bearer {o_tok}"}

    created = client.post(
        "/api/v1/logistics/centres",
        headers=o_headers,
        json={
            "name": "Tumakuru Centre",
            "village_or_town": "Tumakuru",
            "district": "Tumakuru",
            "storage_capacity_kg": 4000,
        },
    )
    assert created.status_code == 201


def test_logistics_claim_and_delivery_stage_sync(client):
    l1, _, h1, _ = _seed_two_farmer_listings(client)
    c = register_user(client, full_name="Meera", role="consumer", email="meera@home.in")
    lp1 = register_user(client, full_name="Driver 1", role="logistics", email="d1@log.in")
    lp2 = register_user(client, full_name="Driver 2", role="logistics", email="d2@log.in")

    hc = {"Authorization": f"Bearer {c.json()['access_token']}"}
    hlp1 = {"Authorization": f"Bearer {lp1.json()['access_token']}"}
    hlp2 = {"Authorization": f"Bearer {lp2.json()['access_token']}"}

    # Consumer places single-farmer order, Farmer 1 accepts
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 10})
    order = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    ).json()
    sub = client.get("/api/v1/orders/farmer/suborders", headers=h1).json()[0]
    client.post(f"/api/v1/orders/farmer/suborders/{sub['id']}/respond", headers=h1, json={"action": "accept"})

    # Logistics partner 1 registers vehicle and sees job
    veh = client.post(
        "/api/v1/logistics/vehicles",
        headers=hlp1,
        json={"vehicle_type": "pickup_van", "registration_number": "KA09AB1234", "capacity_kg": 1000},
    ).json()
    jobs = client.get("/api/v1/logistics/available-jobs", headers=hlp1).json()
    assert len(jobs) == 1

    centres = client.get("/api/v1/logistics/centres", headers=hlp1).json()
    claim = client.post(
        f"/api/v1/logistics/jobs/{sub['id']}/claim",
        headers=hlp1,
        json={"vehicle_id": veh["id"], "collection_centre_id": centres[0]["id"]},
    )
    assert claim.status_code == 201
    delivery_id = claim.json()["id"]

    # Second partner cannot claim the same job or update partner 1's delivery
    assert (
        client.post(f"/api/v1/logistics/jobs/{sub['id']}/claim", headers=hlp2, json={}).status_code == 409
    )
    assert (
        client.patch(
            f"/api/v1/logistics/deliveries/{delivery_id}/stage",
            headers=hlp2,
            json={"stage": "picked_up"},
        ).status_code
        == 403
    )

    # Progress through stages to delivered
    for stage in ("picked_up", "at_collection_centre", "in_transit", "delivered"):
        upd = client.patch(
            f"/api/v1/logistics/deliveries/{delivery_id}/stage",
            headers=hlp1,
            json={"stage": stage, "proof_note": f"Stage {stage} confirmed"},
        )
        assert upd.status_code == 200
        assert upd.json()["stage"] == stage

    # Parent order is now completed
    final_order = client.get(f"/api/v1/orders/{order['id']}", headers=hc).json()
    assert final_order["status"] == "completed"
