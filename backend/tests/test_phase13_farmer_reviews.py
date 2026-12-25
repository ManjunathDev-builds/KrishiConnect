from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_farmer_review_persisted_linked_to_correct_farmer_and_listed(client):
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)
    c = register_user(client, full_name="Ananya Consumer", role="consumer", email="ananya@home.in")
    lp = register_user(client, full_name="Logistics R", role="logistics", email="lpr@log.in")
    hc = {"Authorization": f"Bearer {c.json()['access_token']}"}
    hlp = {"Authorization": f"Bearer {lp.json()['access_token']}"}

    # Place multi-farmer order with Farmer 1 and Farmer 2
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 5})
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l2["id"], "quantity": 5})
    order = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    ).json()

    sub1 = next(s for s in order["suborders"] if s["farmer_id"] == l1["farmer_id"])
    sub2 = next(s for s in order["suborders"] if s["farmer_id"] == l2["farmer_id"])

    # Only Farmer 1 accepts and delivers
    client.post(f"/api/v1/orders/farmer/suborders/{sub1['id']}/respond", headers=h1, json={"action": "accept"})
    delivery = client.post(f"/api/v1/logistics/jobs/{sub1['id']}/claim", headers=hlp, json={}).json()
    client.patch(f"/api/v1/logistics/deliveries/{delivery['id']}/stage", headers=hlp, json={"stage": "delivered"})

    # Consumer reviews Farmer 1
    rev = client.post(
        "/api/v1/reviews",
        headers=hc,
        json={"order_id": order["id"], "target_user_id": sub1["farmer_id"], "rating": 5, "comment": "good"},
    )
    assert rev.status_code == 201

    # Duplicate review for same order & farmer blocked (409)
    dup = client.post(
        "/api/v1/reviews",
        headers=hc,
        json={"order_id": order["id"], "target_user_id": sub1["farmer_id"], "rating": 4},
    )
    assert dup.status_code == 409

    # Undelivered Farmer 2 suborder cannot be reviewed yet (400)
    early_f2 = client.post(
        "/api/v1/reviews",
        headers=hc,
        json={"order_id": order["id"], "target_user_id": sub2["farmer_id"], "rating": 5},
    )
    assert early_f2.status_code == 400

    # Farmer 1 reputation & review list show the review; Farmer 2 has 0 reviews
    f1_rep = client.get(f"/api/v1/reviews/user/{sub1['farmer_id']}").json()
    assert f1_rep["average_rating"] == 5.0
    assert f1_rep["review_count"] == 1

    f1_list = client.get(f"/api/v1/reviews/user/{sub1['farmer_id']}/list").json()
    assert len(f1_list) == 1
    assert f1_list[0]["comment"] == "good"
    assert f1_list[0]["reviewer_name"] == "Ananya Consumer"
    assert f1_list[0]["order_number"] == order["order_number"]

    f2_rep = client.get(f"/api/v1/reviews/user/{sub2['farmer_id']}").json()
    assert f2_rep["review_count"] == 0
