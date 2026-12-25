from tests.test_phase1_auth_rbac import register_user


def _seed_two_farmer_listings(client):
    f1 = register_user(client, full_name="Farmer Mandya", role="farmer", email="fm@farm.in")
    f2 = register_user(client, full_name="Farmer Mysuru", role="farmer", email="fmy@farm.in")
    h1 = {"Authorization": f"Bearer {f1.json()['access_token']}"}
    h2 = {"Authorization": f"Bearer {f2.json()['access_token']}"}

    cats = client.get("/api/v1/categories").json()
    veg_id = next(c["id"] for c in cats if c["slug"] == "vegetables")
    grain_id = next(c["id"] for c in cats if c["slug"] == "grains")

    l1 = client.post(
        "/api/v1/farmer/listings",
        headers=h1,
        json={
            "category_id": veg_id,
            "product_name": "Organic Tomatoes",
            "available_quantity": 50,
            "unit": "kg",
            "asking_price": 30,
            "quality_grade": "organic",
            "farm_location": "Mandya",
            "pickup_location": "Mandya Hub",
        },
    ).json()

    l2 = client.post(
        "/api/v1/farmer/listings",
        headers=h2,
        json={
            "category_id": grain_id,
            "product_name": "Finger Millet (Ragi)",
            "available_quantity": 100,
            "unit": "kg",
            "asking_price": 45,
            "quality_grade": "grade_a",
            "farm_location": "Mysuru",
            "pickup_location": "Mysuru Hub",
        },
    ).json()

    return l1, l2, h1, h2


def test_marketplace_browse_and_filters(client):
    l1, l2, h1, _ = _seed_two_farmer_listings(client)

    all_res = client.get("/api/v1/marketplace/listings")
    assert all_res.status_code == 200
    assert len(all_res.json()) == 2

    veg_res = client.get("/api/v1/marketplace/listings", params={"category_slug": "vegetables"})
    assert len(veg_res.json()) == 1
    assert veg_res.json()[0]["product_name"] == "Organic Tomatoes"

    loc_res = client.get("/api/v1/marketplace/listings", params={"location": "Mysuru"})
    assert len(loc_res.json()) == 1
    assert loc_res.json()[0]["product_name"] == "Finger Millet (Ragi)"

    price_res = client.get("/api/v1/marketplace/listings", params={"max_price": 35})
    assert len(price_res.json()) == 1

    # Pause l1 and ensure it disappears from marketplace
    client.patch(f"/api/v1/farmer/listings/{l1['id']}", headers=h1, json={"listing_status": "paused"})
    after_pause = client.get("/api/v1/marketplace/listings")
    assert len(after_pause.json()) == 1


def test_consumer_profile_and_demands(client):
    c_reg = register_user(client, full_name="Kavya Shetty", role="consumer", email="kavya@home.in")
    c_headers = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    prof = client.patch(
        "/api/v1/consumer/profile",
        headers=c_headers,
        json={"delivery_address": "12 MG Road", "city": "Bengaluru", "pincode": "560001"},
    )
    assert prof.status_code == 200
    assert prof.json()["city"] == "Bengaluru"

    demand = client.post(
        "/api/v1/consumer/demands",
        headers=c_headers,
        json={
            "product_name": "Nati Tomatoes",
            "required_quantity": 10,
            "unit": "kg",
            "quality_grade": "organic",
            "max_budget": 400,
            "delivery_location": "Bengaluru",
            "urgency": "standard",
        },
    )
    assert demand.status_code == 201
    demand_id = demand.json()["id"]

    demands_list = client.get("/api/v1/consumer/demands", headers=c_headers)
    assert demands_list.status_code == 200
    assert len(demands_list.json()) == 1

    cancel = client.delete(f"/api/v1/consumer/demands/{demand_id}", headers=c_headers)
    assert cancel.status_code == 204


def test_multi_farmer_cart_and_stock_limits(client):
    l1, l2, _, _ = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Arjun Kumar", role="consumer", email="arjun@home.in")
    c_headers = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    # Add from farmer 1
    r1 = client.post("/api/v1/consumer/cart", headers=c_headers, json={"listing_id": l1["id"], "quantity": 5})
    assert r1.status_code == 201
    # Add from farmer 2
    r2 = client.post("/api/v1/consumer/cart", headers=c_headers, json={"listing_id": l2["id"], "quantity": 10})
    assert r2.status_code == 201
    cart = r2.json()
    assert cart["total_items"] == 2
    assert len(cart["groups"]) == 2
    # 5*30 + 10*45 = 150 + 450 = 600; 2 farmers * 35 = 70 delivery; grand total = 670
    assert cart["items_subtotal"] == 600.0
    assert cart["estimated_delivery_total"] == 70.0
    assert cart["grand_total"] == 670.0

    # Exceeding available stock (50) fails
    over = client.post("/api/v1/consumer/cart", headers=c_headers, json={"listing_id": l1["id"], "quantity": 46})
    assert over.status_code == 400

    # Update quantity
    item_id = cart["groups"][0]["items"][0]["id"]
    upd = client.patch(f"/api/v1/consumer/cart/{item_id}", headers=c_headers, json={"quantity": 8})
    assert upd.status_code == 200

    # Remove item
    rem = client.delete(f"/api/v1/consumer/cart/{item_id}", headers=c_headers)
    assert rem.status_code == 200
    assert rem.json()["total_items"] == 1
