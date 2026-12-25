from decimal import Decimal

from app.core.security import hash_password
from app.models.finance import FinancialLedgerEntry, LedgerEntryType
from app.models.user import AccountStatus, User, UserRole
from app.services.distance import allocate_shared_delivery_cost
from app.services.finance import compute_commission, record_ledger_entry
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def _create_owner_headers(client, db_session):
    owner = User(
        full_name="Platform Owner",
        email="owner14@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner14@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _seed_farmer_listing_1000(client):
    f1 = register_user(
        client,
        full_name="Ramesh Gowda",
        role="farmer",
        email="ramesh14@farm.in",
    )
    hf1 = {"Authorization": f"Bearer {f1.json()['access_token']}"}
    cats = client.get("/api/v1/categories").json()
    grain_id = next(c["id"] for c in cats if c["slug"] == "grains")
    res = client.post(
        "/api/v1/farmer/listings",
        headers=hf1,
        json={
            "category_id": grain_id,
            "product_name": "Organic Ragi",
            "description": "Mandya finger millet",
            "available_quantity": 50,
            "unit": "kg",
            "asking_price": 100.0,
            "quality_grade": "grade_a",
            "harvest_date": "2026-12-20",
            "availability_date": "2026-12-21",
            "farm_location": "Mandya",
            "pickup_location": "Mandya",
        },
    )
    assert res.status_code == 201, res.text
    listing = res.json()
    return listing, hf1


def test_commission_calculation_and_delivery_exclusion():
    # ₹1,000 product subtotal at 3% = ₹30.00 commission, ₹970.00 net farmer payable
    commission, net_payable = compute_commission(Decimal("1000.00"), Decimal("0.03"))
    assert commission == Decimal("30.00")
    assert net_payable == Decimal("970.00")


def test_end_to_end_commission_settlement_refund_and_prospective_rate(client, db_session):
    ho = _create_owner_headers(client, db_session)
    listing, hf1 = _seed_farmer_listing_1000(client)

    c_reg = register_user(client, full_name="Ananya", role="consumer", email="ananya14@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    l_reg = register_user(client, full_name="Lakshmi Logistics", role="logistics", email="lakshmi14@fleet.in")
    hl = {"Authorization": f"Bearer {l_reg.json()['access_token']}"}
    client.post(
        "/api/v1/logistics/vehicles",
        headers=hl,
        json={"vehicle_type": "mini_truck", "registration_number": "KA-11-AB-1234", "capacity_kg": 1000},
    )

    # Consumer adds 10 kg * ₹100 = ₹1,000 subtotal
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": listing["id"], "quantity": 10})
    checkout = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={
            "delivery_address": "Bengaluru",
            "urgency": "standard",
            "delivery_mode": "shared",
            "accept_split_delivery": True,
        },
    )
    assert checkout.status_code == 201, checkout.text
    order = checkout.json()
    sub = order["suborders"][0]
    assert sub["items_subtotal"] == 1000.0
    assert sub["delivery_fee"] > 0.0
    assert sub["delivery_mode"] == "shared"
    assert sub["commission_rate"] == 0.03
    # Commission is 0 until order is completed/delivered
    assert sub["commission_amount"] == 0.0

    # Farmer accepts suborder
    acc = client.post(
        f"/api/v1/orders/farmer/suborders/{sub['id']}/respond",
        headers=hf1,
        json={"action": "accept"},
    )
    assert acc.status_code == 200

    # Logistics partner claims & delivers suborder
    assign = client.post(
        f"/api/v1/logistics/jobs/{sub['id']}/claim",
        headers=hl,
        json={"delivery_mode": "consolidated"},
    )
    assert assign.status_code == 201, assign.text
    delivery_id = assign.json()["id"]
    delivered = client.patch(
        f"/api/v1/logistics/deliveries/{delivery_id}/stage",
        headers=hl,
        json={"stage": "delivered", "proof_note": "Signed by buyer"},
    )
    assert delivered.status_code == 200

    # After delivery, commission is 3% of ₹1,000 = ₹30.00, excluding delivery charges
    after_delivery = client.get(f"/api/v1/orders/{order['id']}", headers=hc).json()
    assert after_delivery["suborders"][0]["commission_amount"] == 30.0
    assert after_delivery["suborders"][0]["farmer_payable_amount"] == 970.0

    # Owner changes future commission rate to 5% (prospective only)
    rate_upd = client.put(
        "/api/v1/owner/settings/farmer_commission_rate",
        headers=ho,
        json={"value": "0.05", "description": "Pilot phase 2 rate"},
    )
    assert rate_upd.status_code == 200

    # Existing order's snapshot must remain 0.03 / ₹30.00
    existing_order = client.get(f"/api/v1/orders/{order['id']}", headers=hc).json()
    assert existing_order["suborders"][0]["commission_rate"] == 0.03
    assert existing_order["suborders"][0]["commission_amount"] == 30.0

    # Settings history recorded who changed it
    hist = client.get("/api/v1/owner/financials/settings-history", headers=ho).json()
    assert any(h["setting_key"] == "farmer_commission_rate" and h["new_value"] == "0.05" for h in hist)

    # Partial refund of ₹500 product -> reverses 50% of commission (₹15.00)
    partial_ref = client.post(
        f"/api/v1/orders/{order['id']}/refund",
        headers=ho,
        json={
            "suborder_id": sub["id"],
            "refund_product_amount": 500.0,
            "refund_delivery_amount": 0.0,
            "reason": "Partial quality damage",
        },
    )
    assert partial_ref.status_code == 200, partial_ref.text
    ref_sub = partial_ref.json()["suborders"][0]
    assert ref_sub["refunded_amount"] == 500.0
    assert ref_sub["commission_amount"] == 15.0
    assert ref_sub["farmer_payable_amount"] == 485.0

    # Remaining full refund of ₹500 product -> reverses remaining ₹15.00 commission
    full_ref = client.post(
        f"/api/v1/orders/{order['id']}/refund",
        headers=ho,
        json={
            "suborder_id": sub["id"],
            "refund_product_amount": 500.0,
            "refund_delivery_amount": 0.0,
            "reason": "Remaining refund",
        },
    )
    assert full_ref.status_code == 200
    full_sub = full_ref.json()["suborders"][0]
    assert full_sub["commission_amount"] == 0.0
    assert full_sub["farmer_payable_amount"] == 0.0

    # Financial summary & CSV export work and keep metrics distinct
    summary = client.get("/api/v1/owner/financials/summary", headers=ho).json()
    assert summary["total_gmv_inr"] == 1000.0
    assert summary["gross_commission_inr"] == 30.0
    assert summary["commission_reversals_inr"] == 30.0
    assert summary["net_commission_revenue_inr"] == 0.0
    assert summary["refunds_inr"] == 1000.0
    assert summary["customer_delivery_collections_inr"] > 0.0

    csv_res = client.get("/api/v1/owner/financials/export", headers=ho)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "farmer_commission" in csv_res.text


def test_multi_farmer_order_and_cancelled_order_no_commission(client, db_session):
    ho = _create_owner_headers(client, db_session)
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)

    c_reg = register_user(client, full_name="Kiran", role="consumer", email="kiran14@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    # Add 10 kg * ₹30 = ₹300 (Farmer 1) and 20 kg * ₹45 = ₹900 (Farmer 2)
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 10})
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l2["id"], "quantity": 20})

    checkout = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "delivery_mode": "direct", "accept_split_delivery": True},
    )
    assert checkout.status_code == 201
    order = checkout.json()
    assert len(order["suborders"]) == 2
    sub_by_subtotal = {s["items_subtotal"]: s for s in order["suborders"]}
    assert sub_by_subtotal[300.0]["commission_rate"] == 0.03
    assert sub_by_subtotal[900.0]["commission_rate"] == 0.03
    assert sub_by_subtotal[300.0]["commission_amount"] == 0.0
    assert sub_by_subtotal[900.0]["commission_amount"] == 0.0

    # Cancel order before completion -> no commission earned in ledger
    cancel = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=hc)
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"

    summary = client.get("/api/v1/owner/financials/summary", headers=ho).json()
    assert summary["net_commission_revenue_inr"] == 0.0
    assert summary["completed_orders_count"] == 0


def test_hybrid_delivery_comparison_and_shared_allocation(client):
    c_reg = register_user(client, full_name="Quote Buyer", role="consumer", email="quote14@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    # Direct vs Shared vs Collection Centre vs Regional Hub quote comparison
    res = client.post(
        "/api/v1/logistics/quote-delivery",
        headers=hc,
        json={
            "pickup_location": "Mandya",
            "dropoff_location": "Bengaluru",
            "quantity_kg": 40.0,
            "urgency": "standard",
        },
    )
    assert res.status_code == 200, res.text
    quotes = {q["mode"]: q for q in res.json()}
    assert "direct" in quotes
    assert "shared" in quotes
    assert quotes["shared"]["estimated_cost"] < quotes["direct"]["estimated_cost"]
    assert quotes["direct"]["is_estimate"] is True

    # Fair shared cost allocation based on weight + route contribution
    alloc = allocate_shared_delivery_cost(100.0, [30.0, 70.0], [1.0, 1.2])
    assert round(alloc[0] + alloc[1], 2) == 100.0
    assert alloc[1] > alloc[0]


def test_business_subscription_and_farmtrust_paid_verification(client, db_session):
    ho = _create_owner_headers(client, db_session)
    b_reg = register_user(client, full_name="FreshMart B2B", role="business", email="buyer14@freshmart.in")
    hb = {"Authorization": f"Bearer {b_reg.json()['access_token']}"}

    # Requires explicit approval
    no_approve = client.post(
        "/api/v1/business/subscription/subscribe-sandbox",
        headers=hb,
        json={"approved": False, "auto_renew": True},
    )
    assert no_approve.status_code == 400

    # Approved activation at ₹499/month
    sub_res = client.post(
        "/api/v1/business/subscription/subscribe-sandbox",
        headers=hb,
        json={"approved": True, "auto_renew": True},
    )
    assert sub_res.status_code == 201, sub_res.text
    sub = sub_res.json()
    assert sub["monthly_price_inr"] == 499.0
    assert sub["status"] == "active_sandbox"

    # Cancellation works
    cancel_res = client.post("/api/v1/business/subscription/cancel", headers=hb)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    # FarmTrust paid lab verification requires approve_fee=True and does NOT auto-verify
    listing, hf1 = _seed_farmer_listing_1000(client)
    ft_no_fee = client.post(
        "/api/v1/farmtrust/requests",
        headers=hf1,
        json={
            "listing_id": listing["id"],
            "verification_type": "lab_residue_test",
            "approve_fee": False,
        },
    )
    assert ft_no_fee.status_code == 400

    ft_ok = client.post(
        "/api/v1/farmtrust/requests",
        headers=hf1,
        json={
            "listing_id": listing["id"],
            "verification_type": "lab_residue_test",
            "approve_fee": True,
            "evidence_note": "Batch #14 sample",
        },
    )
    assert ft_ok.status_code == 201, ft_ok.text
    ft = ft_ok.json()
    assert ft["fee_paid_inr"] == 199.0
    assert ft["status"] == "verification_requested"

    summary = client.get("/api/v1/owner/financials/summary", headers=ho).json()
    assert summary["subscription_revenue_inr"] == 499.0
    assert summary["farmtrust_revenue_inr"] == 199.0


def test_duplicate_ledger_idempotency_prevention(db_session):
    e1 = record_ledger_entry(
        db_session,
        entry_type=LedgerEntryType.FARMER_COMMISSION.value,
        direction="credit",
        amount_inr=Decimal("30.00"),
        reference_type="suborder",
        reference_id="sub-1",
        idempotency_key="suborder:sub-1:commission",
    )
    e2 = record_ledger_entry(
        db_session,
        entry_type=LedgerEntryType.FARMER_COMMISSION.value,
        direction="credit",
        amount_inr=Decimal("30.00"),
        reference_type="suborder",
        reference_id="sub-1",
        idempotency_key="suborder:sub-1:commission",
    )
    db_session.commit()
    assert e1.id == e2.id
    count = (
        db_session.query(FinancialLedgerEntry)
        .filter(FinancialLedgerEntry.idempotency_key == "suborder:sub-1:commission")
        .count()
    )
    assert count == 1
