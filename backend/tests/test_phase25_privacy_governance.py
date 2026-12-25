from app.core.security import hash_password
from app.models.finance import FinancialLedgerEntry, LedgerEntryType
from app.models.order import ParentOrder, ParentOrderStatus
from app.models.user import AccountStatus, User, UserRole
from app.services.finance import record_ledger_entry
from tests.test_phase1_auth_rbac import register_user


def _create_owner_headers(client, db_session):
    owner = User(
        full_name="Owner 25",
        email="owner25@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner25@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_privacy_consent_my_data_and_deletion_preserves_financial_records(client, db_session):
    ho = _create_owner_headers(client, db_session)
    c1 = register_user(client, full_name="Privacy User", role="consumer", email="priv25@home.in")
    hc1 = {"Authorization": f"Bearer {c1.json()['access_token']}"}
    uid = c1.json()["user"]["id"]

    # Public privacy notice works
    notice = client.get("/api/v1/privacy/notice")
    assert notice.status_code == 200
    assert notice.json()["status"] == "draft_pending_legal_review"

    # Record consent
    con = client.post(
        "/api/v1/privacy/consent",
        headers=hc1,
        json={"policy_type": "privacy_policy", "policy_version": "2026-12-v1-draft", "accepted": True},
    )
    assert con.status_code == 201
    assert len(client.get("/api/v1/privacy/consents", headers=hc1).json()) == 1

    # Seed an order & financial ledger entry for this user
    order = ParentOrder(
        order_number="KC-PRIV25",
        buyer_id=uid,
        buyer_role="consumer",
        delivery_address="Bengaluru",
        items_subtotal=500.0,
        delivery_total=40.0,
        grand_total=540.0,
        status=ParentOrderStatus.COMPLETED.value,
    )
    db_session.add(order)
    db_session.flush()
    record_ledger_entry(
        db_session,
        entry_type=LedgerEntryType.PRODUCT_GMV.value,
        direction="memo",
        amount_inr=500.0,
        reference_type="order",
        reference_id=order.id,
        parent_order_id=order.id,
        user_id=uid,
        idempotency_key=f"priv25:{order.id}",
    )
    db_session.commit()

    # My-data returns only own data
    my_data = client.get("/api/v1/privacy/my-data", headers=hc1).json()
    assert my_data["profile"]["email"] == "priv25@home.in"
    assert my_data["activity_counts"]["orders_count"] == 1

    # Submit account deletion request; duplicate pending request rejected (409)
    del_req = client.post(
        "/api/v1/privacy/account-request",
        headers=hc1,
        json={"request_type": "deletion", "reason": "Closing account"},
    )
    assert del_req.status_code == 201
    req_id = del_req.json()["id"]
    assert del_req.json()["retained_financial_records_count"] == 2
    assert (
        client.post(
            "/api/v1/privacy/account-request",
            headers=hc1,
            json={"request_type": "deletion"},
        ).status_code
        == 409
    )

    # Non-owner blocked from reviewing deletion requests
    assert client.get("/api/v1/owner/privacy/deletion-requests", headers=hc1).status_code == 403

    # Owner approves anonymization -> PII cleared, financial & order records preserved!
    rev = client.patch(
        f"/api/v1/owner/privacy/deletion-requests/{req_id}",
        headers=ho,
        json={"decision": "approved_anonymized", "review_notes": "Anonymized per request"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "approved_anonymized"

    db_session.expire_all()
    anon_user = db_session.get(User, uid)
    assert anon_user.email is None
    assert anon_user.phone is None
    assert anon_user.status == "suspended"
    assert db_session.get(ParentOrder, order.id) is not None
    assert (
        db_session.query(FinancialLedgerEntry)
        .filter(FinancialLedgerEntry.idempotency_key == f"priv25:{order.id}")
        .count()
        == 1
    )
