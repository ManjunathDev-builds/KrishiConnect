from app.core.security import hash_password
from app.models.order import FarmerSuborder, ParentOrder, ParentOrderStatus, SuborderStatus
from app.models.revenue import Review
from app.models.user import AccountStatus, User, UserRole
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def _create_owner_headers(client, db_session):
    owner = User(
        full_name="Owner 20",
        email="owner20@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner20@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_farmtrust_correction_requested_and_marketplace_protection_flags(client, db_session):
    ho = _create_owner_headers(client, db_session)
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)

    # Farmer requests FarmTrust verification
    req = client.post(
        "/api/v1/farmtrust/requests",
        headers=h1,
        json={"listing_id": l1["id"], "farmer_notes": "Batch 20"},
    )
    assert req.status_code == 201
    ver_id = req.json()["id"]

    # Non-owner cannot inspect or request correction
    assert (
        client.patch(
            f"/api/v1/farmtrust/{ver_id}/inspect",
            headers=h1,
            json={"status": "correction_requested"},
        ).status_code
        == 403
    )

    # Owner requests correction
    corr = client.patch(
        f"/api/v1/farmtrust/{ver_id}/inspect",
        headers=ho,
        json={"status": "correction_requested", "inspection_notes": "Please upload clearer harvest photo"},
    )
    assert corr.status_code == 200
    assert corr.json()["status"] == "correction_requested"

    # Suspiciously low-priced listing triggers human-review flag without blocking/accusing
    cats = client.get("/api/v1/categories").json()
    veg_id = next(c["id"] for c in cats if c["slug"] == "vegetables")
    client.post(
        "/api/v1/farmer/listings",
        headers=h1,
        json={
            "category_id": veg_id,
            "product_name": "Suspicious Cheap Tomatoes",
            "available_quantity": 20,
            "unit": "kg",
            "asking_price": 1.0,
            "quality_grade": "standard",
            "farm_location": "Mandya",
            "pickup_location": "Mandya",
        },
    )

    # Non-owner blocked from trust-safety flags
    assert client.get("/api/v1/owner/trust-safety/flags", headers=h1).status_code == 403
    flags = client.get("/api/v1/owner/trust-safety/flags", headers=ho).json()
    assert any(f["flag_type"] == "suspicious_price" and f["requires_human_review"] is True for f in flags)


def test_review_reporting_and_owner_moderation(client, db_session):
    ho = _create_owner_headers(client, db_session)
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Reviewer 20", role="consumer", email="rev20@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    buyer_id = c_reg.json()["user"]["id"]
    farmer_id = l1["farmer_id"]

    order = ParentOrder(
        order_number="KC-REV20",
        buyer_id=buyer_id,
        buyer_role="consumer",
        delivery_address="Bengaluru",
        items_subtotal=300.0,
        delivery_total=40.0,
        grand_total=340.0,
        status=ParentOrderStatus.COMPLETED.value,
    )
    db_session.add(order)
    db_session.flush()
    db_session.add(
        FarmerSuborder(
            suborder_number="KC-REV20-1",
            parent_order_id=order.id,
            farmer_id=farmer_id,
            pickup_location="Mandya",
            items_subtotal=300.0,
            delivery_fee=40.0,
            suborder_total=340.0,
            status=SuborderStatus.DELIVERED.value,
        )
    )
    db_session.commit()

    rev = client.post(
        "/api/v1/reviews",
        headers=hc,
        json={"order_id": order.id, "target_user_id": farmer_id, "rating": 5, "comment": "Fresh produce"},
    )
    assert rev.status_code == 201
    rev_id = rev.json()["id"]

    # Report review -> hidden from public list & appears in Trust & Safety flags
    rep = client.post(f"/api/v1/reviews/{rev_id}/report", headers=h1, json={"reason": "Spam check"})
    assert rep.status_code == 200
    assert rep.json()["is_flagged"] is True
    assert len(client.get(f"/api/v1/reviews/user/{farmer_id}/list").json()) == 0

    flags = client.get("/api/v1/owner/trust-safety/flags", headers=ho).json()
    assert any(f["flag_type"] == "flagged_review" and f["target_id"] == rev_id for f in flags)

    # Non-owner cannot moderate
    assert (
        client.patch(f"/api/v1/reviews/{rev_id}/moderate", headers=h1, json={"action": "unflag"}).status_code == 403
    )

    # Owner unflags -> visible again
    mod = client.patch(
        f"/api/v1/reviews/{rev_id}/moderate",
        headers=ho,
        json={"action": "unflag", "notes": "Verified genuine review"},
    )
    assert mod.status_code == 200
    assert mod.json()["is_flagged"] is False
    assert len(client.get(f"/api/v1/reviews/user/{farmer_id}/list").json()) == 1
