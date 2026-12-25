from app.core.security import hash_password
from app.models.user import AccountStatus, User, UserRole
from tests.test_phase1_auth_rbac import register_user


def test_farmtrust_lot_level_verification_and_rbac(client, db_session):
    f = register_user(client, full_name="Shiva Kumar", role="farmer", email="shiva@farm.in")
    hf = {"Authorization": f"Bearer {f.json()['access_token']}"}

    cats = client.get("/api/v1/categories").json()
    veg_id = next(c["id"] for c in cats if c["slug"] == "vegetables")

    lot_a = client.post(
        "/api/v1/farmer/listings",
        headers=hf,
        json={
            "category_id": veg_id,
            "product_name": "Organic Beans",
            "available_quantity": 40,
            "unit": "kg",
            "asking_price": 60,
            "quality_grade": "organic",
            "farm_location": "Mandya",
            "pickup_location": "Mandya",
        },
    ).json()

    lot_b = client.post(
        "/api/v1/farmer/listings",
        headers=hf,
        json={
            "category_id": veg_id,
            "product_name": "Carrots",
            "available_quantity": 30,
            "unit": "kg",
            "asking_price": 45,
            "quality_grade": "grade_a",
            "farm_location": "Mandya",
            "pickup_location": "Mandya",
        },
    ).json()

    # Farmer requests verification for Lot A only
    req = client.post(
        "/api/v1/farmtrust/requests",
        headers=hf,
        json={"listing_id": lot_a["id"], "farmer_notes": "Grown with zero chemical pesticides"},
    )
    assert req.status_code == 201
    ver_id = req.json()["id"]
    assert req.json()["status"] == "verification_requested"

    # Farmer cannot self-approve inspection
    assert (
        client.patch(
            f"/api/v1/farmtrust/{ver_id}/inspect",
            headers=hf,
            json={"status": "verified", "quality_score": 99},
        ).status_code
        == 403
    )

    # Owner inspects Lot A and marks verified
    owner = User(
        full_name="FarmTrust Inspector",
        email="inspector@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    o_tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "inspector@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    ho = {"Authorization": f"Bearer {o_tok}"}

    insp = client.patch(
        f"/api/v1/farmtrust/{ver_id}/inspect",
        headers=ho,
        json={"status": "verified", "quality_score": 94, "inspection_notes": "Passed residue & moisture check"},
    )
    assert insp.status_code == 200
    assert insp.json()["status"] == "verified"
    assert insp.json()["quality_score"] == 94

    # Lot A is verified, Lot B remains not_verified (no farmer-level auto-verification)
    listings = {item["id"]: item for item in client.get("/api/v1/farmer/listings", headers=hf).json()}
    assert listings[lot_a["id"]]["verification_status"] == "verified"
    assert listings[lot_b["id"]]["verification_status"] == "not_verified"

    # Public digital verification record lookup
    rec_a = client.get(f"/api/v1/farmtrust/listings/{lot_a['id']}")
    assert rec_a.status_code == 200
    assert rec_a.json()["lot_code"].startswith("FT-")
    rec_b = client.get(f"/api/v1/farmtrust/listings/{lot_b['id']}")
    assert rec_b.status_code == 200
    assert rec_b.json() is None
