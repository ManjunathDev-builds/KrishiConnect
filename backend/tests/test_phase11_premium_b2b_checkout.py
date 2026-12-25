from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_consumer_premium_discount_applied_at_checkout(client):
    l1, _, _, _ = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Deepa Rao", role="consumer", email="deepa@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    # Activate Consumer Premium (10% delivery discount, cap Rs 50)
    sub = client.post("/api/v1/premium/subscribe-sandbox", headers=hc)
    assert sub.status_code == 201

    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 10})
    cart = client.get("/api/v1/consumer/cart", headers=hc).json()
    assert cart["premium_discount"] == 3.5  # 10% of Rs 35 estimated delivery
    assert cart["grand_total"] == round(cart["items_subtotal"] + cart["estimated_delivery_total"] - 3.5, 2)

    order = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    ).json()
    expected_discount = min(round(order["delivery_total"] * 0.10, 2), 50.0)
    assert order["premium_discount"] == expected_discount
    assert order["grand_total"] == round(order["items_subtotal"] + order["delivery_total"] - expected_discount, 2)


def test_business_buyer_b2b_checkout(client):
    l1, l2, _, _ = _seed_two_farmer_listings(client)
    b_reg = register_user(client, full_name="Metro Grocers", role="business", email="po@metro.in")
    hb = {"Authorization": f"Bearer {b_reg.json()['access_token']}"}

    confirm = client.post(
        "/api/v1/matching/confirm-to-cart",
        headers=hb,
        json={
            "accept_split_delivery": True,
            "items": [
                {"listing_id": l1["id"], "quantity": 20},
                {"listing_id": l2["id"], "quantity": 30},
            ],
        },
    )
    assert confirm.status_code == 201

    order = client.post(
        "/api/v1/orders/checkout",
        headers=hb,
        json={"delivery_address": "Yeshwanthpur, Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    )
    assert order.status_code == 201
    data = order.json()
    assert data["buyer_role"] == "business"
    assert len(data["suborders"]) == 2
