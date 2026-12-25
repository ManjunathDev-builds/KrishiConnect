from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_multi_farmer_checkout_partial_reject_and_cancel(client):
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Priya Nair", role="consumer", email="priya@home.in")
    c_other = register_user(client, full_name="Other Buyer", role="consumer", email="other@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}
    hc_other = {"Authorization": f"Bearer {c_other.json()['access_token']}"}

    # Add 10 kg from Farmer 1 (Mandya, Rs 30/kg, stock 50) & 20 kg from Farmer 2 (Mysuru, Rs 45/kg, stock 100)
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 10})
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l2["id"], "quantity": 20})

    # Rejects split if accept_split_delivery=False
    no_split = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": False},
    )
    assert no_split.status_code == 400

    # Checkout succeeds with split delivery
    checkout = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    )
    assert checkout.status_code == 201, checkout.text
    order = checkout.json()
    assert len(order["suborders"]) == 2
    assert order["items_subtotal"] == 1200.0  # 10*30 + 20*45
    assert order["status"] == "placed"

    # Cart is now empty
    assert client.get("/api/v1/consumer/cart", headers=hc).json()["total_items"] == 0

    # Inventory was reserved on farmer listings
    f1_listings = client.get("/api/v1/farmer/listings", headers=h1).json()
    assert f1_listings[0]["available_quantity"] == 40.0
    assert f1_listings[0]["reserved_quantity"] == 10.0

    # Other consumer cannot view or cancel order
    assert client.get(f"/api/v1/orders/{order['id']}", headers=hc_other).status_code == 403
    assert client.post(f"/api/v1/orders/{order['id']}/cancel", headers=hc_other).status_code == 403

    # Farmer 1 accepts their suborder; Farmer 2 cannot respond to Farmer 1's suborder
    sub1 = client.get("/api/v1/orders/farmer/suborders", headers=h1).json()[0]
    sub2 = client.get("/api/v1/orders/farmer/suborders", headers=h2).json()[0]

    assert (
        client.post(
            f"/api/v1/orders/farmer/suborders/{sub1['id']}/respond",
            headers=h2,
            json={"action": "accept"},
        ).status_code
        == 403
    )

    acc1 = client.post(
        f"/api/v1/orders/farmer/suborders/{sub1['id']}/respond",
        headers=h1,
        json={"action": "accept"},
    )
    assert acc1.status_code == 200
    assert acc1.json()["status"] == "farmer_accepted"

    # Farmer 2 rejects their suborder -> stock restored & parent totals recalculated
    rej2 = client.post(
        f"/api/v1/orders/farmer/suborders/{sub2['id']}/respond",
        headers=h2,
        json={"action": "reject", "reason": "Rain delayed harvest"},
    )
    assert rej2.status_code == 200
    assert rej2.json()["status"] == "rejected"

    f2_listings = client.get("/api/v1/farmer/listings", headers=h2).json()
    assert f2_listings[0]["available_quantity"] == 100.0
    assert f2_listings[0]["reserved_quantity"] == 0.0

    updated_order = client.get(f"/api/v1/orders/{order['id']}", headers=hc).json()
    assert updated_order["status"] == "partially_accepted"
    assert updated_order["items_subtotal"] == 300.0  # Only Farmer 1's 10*30 remains

    # Consumer cancels remaining accepted suborder -> stock restored & refund_pending
    cancelled = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=hc)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["payment_status"] == "refund_pending"

    f1_after = client.get("/api/v1/farmer/listings", headers=h1).json()
    assert f1_after[0]["available_quantity"] == 50.0
    assert f1_after[0]["reserved_quantity"] == 0.0
