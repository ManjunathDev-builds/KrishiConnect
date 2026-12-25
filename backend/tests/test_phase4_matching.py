from tests.test_phase1_auth_rbac import register_user


def test_matching_engine_single_and_split_modes(client):
    f1 = register_user(client, full_name="Mandya Farmer", role="farmer", email="f1m@farm.in")
    f2 = register_user(client, full_name="Hassan Farmer", role="farmer", email="f2h@farm.in")
    c = register_user(client, full_name="Bengaluru Consumer", role="consumer", email="cb@home.in")

    h1 = {"Authorization": f"Bearer {f1.json()['access_token']}"}
    h2 = {"Authorization": f"Bearer {f2.json()['access_token']}"}
    hc = {"Authorization": f"Bearer {c.json()['access_token']}"}

    cats = client.get("/api/v1/categories").json()
    veg_id = next(cat["id"] for cat in cats if cat["slug"] == "vegetables")

    # Farmer 1 has 15 kg tomatoes at Rs 30/kg in Mandya
    l1 = client.post(
        "/api/v1/farmer/listings",
        headers=h1,
        json={
            "category_id": veg_id,
            "product_name": "Nati Tomatoes",
            "available_quantity": 15,
            "unit": "kg",
            "asking_price": 30,
            "quality_grade": "organic",
            "farm_location": "Mandya",
            "pickup_location": "Mandya",
        },
    ).json()

    # Farmer 2 has 20 kg tomatoes at Rs 34/kg in Hassan
    l2 = client.post(
        "/api/v1/farmer/listings",
        headers=h2,
        json={
            "category_id": veg_id,
            "product_name": "Nati Tomatoes",
            "available_quantity": 20,
            "unit": "kg",
            "asking_price": 34,
            "quality_grade": "organic",
            "farm_location": "Hassan",
            "pickup_location": "Hassan",
        },
    ).json()

    # Consumer posts demand for 25 kg organic tomatoes -> requires split across Farmer 1 + Farmer 2
    demand = client.post(
        "/api/v1/consumer/demands",
        headers=hc,
        json={
            "product_name": "Tomatoes",
            "required_quantity": 25,
            "unit": "kg",
            "quality_grade": "organic",
            "max_budget": 1500,
            "delivery_location": "Bengaluru",
            "urgency": "standard",
        },
    ).json()

    match_res = client.post(f"/api/v1/matching/demands/{demand['id']}/run", headers=hc)
    assert match_res.status_code == 200, match_res.text
    data = match_res.json()
    assert data["smart_match"]["is_fully_matched"] is True
    assert data["smart_match"]["requires_split_delivery"] is True
    assert data["smart_match"]["total_matched_quantity"] == 25.0
    assert len(data["choose_farmer_options"]) == 2
    assert data["choose_farmer_options"][0]["estimated_distance_km"] > 0

    # Confirming split delivery without accept_split_delivery=True is rejected
    rejected = client.post(
        "/api/v1/matching/confirm-to-cart",
        headers=hc,
        json={
            "demand_id": demand["id"],
            "accept_split_delivery": False,
            "items": [
                {"listing_id": l1["id"], "quantity": 15},
                {"listing_id": l2["id"], "quantity": 10},
            ],
        },
    )
    assert rejected.status_code == 400

    # Confirming with accept_split_delivery=True succeeds and populates cart
    confirmed = client.post(
        "/api/v1/matching/confirm-to-cart",
        headers=hc,
        json={
            "demand_id": demand["id"],
            "accept_split_delivery": True,
            "items": [
                {"listing_id": l1["id"], "quantity": 15},
                {"listing_id": l2["id"], "quantity": 10},
            ],
        },
    )
    assert confirmed.status_code == 201
    assert confirmed.json()["total_items"] == 2
