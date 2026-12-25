from tests.test_phase1_auth_rbac import register_user


def test_categories_seeded(client):
    res = client.get("/api/v1/categories")
    assert res.status_code == 200
    slugs = {c["slug"] for c in res.json()}
    assert {"vegetables", "fruits", "grains", "pulses", "dairy"}.issubset(slugs)


def test_farmer_profile_and_listing_lifecycle(client):
    reg = register_user(client, full_name="Basavaraj Patil", role="farmer", phone="+919988776655")
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Update farmer profile
    prof_res = client.patch(
        "/api/v1/farmer/profile",
        headers=headers,
        json={
            "farm_name": "Kaveri Organic Farm",
            "village": "Srirangapatna",
            "taluk": "Srirangapatna",
            "district": "Mandya",
            "pincode": "571438",
            "bio": "Pesticide-free vegetables and pulses",
        },
    )
    assert prof_res.status_code == 200
    assert prof_res.json()["farm_name"] == "Kaveri Organic Farm"

    # Fetch categories
    cats = client.get("/api/v1/categories").json()
    veg_id = next(c["id"] for c in cats if c["slug"] == "vegetables")

    # Create listing
    create_res = client.post(
        "/api/v1/farmer/listings",
        headers=headers,
        json={
            "category_id": veg_id,
            "product_name": "Nati Tomatoes",
            "description": "Freshly harvested heirloom tomatoes",
            "available_quantity": 120,
            "unit": "kg",
            "asking_price": 32.5,
            "quality_grade": "organic",
            "harvest_date": "2026-12-24",
            "availability_date": "2026-12-25",
            "farm_location": "Srirangapatna, Mandya",
            "pickup_location": "Mandya Collection Point",
        },
    )
    assert create_res.status_code == 201, create_res.text
    listing = create_res.json()
    assert listing["verification_status"] == "not_verified"
    assert listing["listing_status"] == "active"
    listing_id = listing["id"]

    # Negative quantity rejected
    bad_qty = client.patch(
        f"/api/v1/farmer/listings/{listing_id}",
        headers=headers,
        json={"available_quantity": -5},
    )
    assert bad_qty.status_code == 422

    # Setting quantity to 0 marks sold_out; restocking restores active
    zero_res = client.patch(
        f"/api/v1/farmer/listings/{listing_id}",
        headers=headers,
        json={"available_quantity": 0},
    )
    assert zero_res.status_code == 200
    assert zero_res.json()["listing_status"] == "sold_out"

    restock_res = client.patch(
        f"/api/v1/farmer/listings/{listing_id}",
        headers=headers,
        json={"available_quantity": 45},
    )
    assert restock_res.status_code == 200
    assert restock_res.json()["listing_status"] == "active"

    # Archive listing
    del_res = client.delete(f"/api/v1/farmer/listings/{listing_id}", headers=headers)
    assert del_res.status_code == 204
    active_list = client.get("/api/v1/farmer/listings", headers=headers).json()
    assert len(active_list) == 0


def test_farmer_ownership_and_role_isolation(client):
    farmer_a = register_user(client, full_name="Farmer A", role="farmer", email="fa@farm.in")
    farmer_b = register_user(client, full_name="Farmer B", role="farmer", email="fb@farm.in")
    consumer = register_user(client, full_name="Consumer C", role="consumer", email="cc@home.in")

    headers_a = {"Authorization": f"Bearer {farmer_a.json()['access_token']}"}
    headers_b = {"Authorization": f"Bearer {farmer_b.json()['access_token']}"}
    headers_c = {"Authorization": f"Bearer {consumer.json()['access_token']}"}

    # Consumer blocked from farmer endpoints
    assert client.get("/api/v1/farmer/listings", headers=headers_c).status_code == 403

    cats = client.get("/api/v1/categories").json()
    cat_id = cats[0]["id"]
    listing = client.post(
        "/api/v1/farmer/listings",
        headers=headers_a,
        json={
            "category_id": cat_id,
            "product_name": "Ragi",
            "available_quantity": 50,
            "unit": "kg",
            "asking_price": 45,
            "farm_location": "Hassan",
            "pickup_location": "Hassan Hub",
        },
    ).json()

    # Farmer B cannot edit or archive Farmer A's listing
    assert (
        client.patch(
            f"/api/v1/farmer/listings/{listing['id']}",
            headers=headers_b,
            json={"asking_price": 10},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/farmer/listings/{listing['id']}", headers=headers_b).status_code == 403
