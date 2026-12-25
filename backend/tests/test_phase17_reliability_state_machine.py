from app.models.order import Notification
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_request_id_and_consistent_error_envelope(client):
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert "x-request-id" in ready.headers

    res = client.get("/api/v1/orders/non-existent-id")
    # Unauthenticated returns 401 with request_id and code
    assert res.status_code == 401
    assert "x-request-id" in res.headers
    body = res.json()
    assert body["code"] == "http_401"
    assert body["request_id"] == res.headers["x-request-id"]

    # Validation error returns 422 with request_id and code
    bad_login = client.post("/api/v1/auth/login", json={})
    assert bad_login.status_code == 422
    assert bad_login.json()["code"] == "validation_error"
    assert bad_login.json()["request_id"] == bad_login.headers["x-request-id"]


def test_checkout_idempotency_prevents_duplicate_orders_and_double_reservation(client):
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Idem Consumer", role="consumer", email="idem17@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 5})

    payload = {
        "delivery_address": "Bengaluru",
        "urgency": "standard",
        "delivery_mode": "direct",
        "accept_split_delivery": True,
        "idempotency_key": "idem-order-001",
    }
    first = client.post("/api/v1/orders/checkout", headers=hc, json=payload)
    assert first.status_code == 201, first.text

    # Re-sending same checkout request with same idempotency_key returns original order without error or duplicate
    second = client.post("/api/v1/orders/checkout", headers=hc, json=payload)
    assert second.status_code == 201
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["order_number"] == first.json()["order_number"]

    # Stock was reserved only once (50 - 5 = 45)
    listings = client.get("/api/v1/farmer/listings", headers=h1).json()
    assert listings[0]["available_quantity"] == 45.0


def test_delivery_state_machine_rejects_invalid_backward_transitions(client):
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="State Buyer", role="consumer", email="state17@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}
    l_reg = register_user(client, full_name="State Driver", role="logistics", email="driver17@fleet.in")
    hl = {"Authorization": f"Bearer {l_reg.json()['access_token']}"}

    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 5})
    order = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    ).json()
    sub_id = order["suborders"][0]["id"]

    client.post(f"/api/v1/orders/farmer/suborders/{sub_id}/respond", headers=h1, json={"action": "accept"})
    delivery_id = client.post(
        f"/api/v1/logistics/jobs/{sub_id}/claim",
        headers=hl,
        json={"delivery_mode": "direct"},
    ).json()["id"]

    # Deliver order
    ok = client.patch(
        f"/api/v1/logistics/deliveries/{delivery_id}/stage",
        headers=hl,
        json={"stage": "delivered"},
    )
    assert ok.status_code == 200

    # Cannot revert delivered -> picked_up
    invalid = client.patch(
        f"/api/v1/logistics/deliveries/{delivery_id}/stage",
        headers=hl,
        json={"stage": "picked_up"},
    )
    assert invalid.status_code == 409


def test_notification_delivery_status_and_retry(client, db_session):
    c_reg = register_user(client, full_name="Note User", role="consumer", email="note17@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}
    uid = c_reg.json()["user"]["id"]

    note = Notification(
        user_id=uid,
        title="Order Update",
        message="Dispatch scheduled",
        delivery_status="failed",
        retry_count=0,
        last_error="Temporary gateway timeout",
    )
    db_session.add(note)
    db_session.commit()

    retried = client.post(f"/api/v1/orders/notifications/{note.id}/retry", headers=hc)
    assert retried.status_code == 200
    body = retried.json()
    assert body["delivery_status"] == "sent"
    assert body["retry_count"] == 1
    assert body["last_error"] is None
