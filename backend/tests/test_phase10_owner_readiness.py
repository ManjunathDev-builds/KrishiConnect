from app.core.security import hash_password
from app.models.user import AccountStatus, User, UserRole
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_owner_analytics_categories_and_support_workflow(client, db_session):
    _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Vikram", role="consumer", email="vikram@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    # Consumer submits support ticket
    ticket_res = client.post(
        "/api/v1/support/tickets",
        headers=hc,
        json={"subject": "Delivery delay inquiry", "description": "Need ETA update for Mandya lot."},
    )
    assert ticket_res.status_code == 201
    ticket_id = ticket_res.json()["id"]

    # Consumer blocked from Owner endpoints
    assert client.get("/api/v1/owner/support-tickets", headers=hc).status_code == 403
    assert (
        client.post(
            "/api/v1/owner/categories",
            headers=hc,
            json={"slug": "millets", "name_en": "Millets"},
        ).status_code
        == 403
    )

    # Owner logs in
    owner = User(
        full_name="Super Admin",
        email="super@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    o_tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "super@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    ho = {"Authorization": f"Bearer {o_tok}"}

    overview = client.get("/api/v1/owner/overview", headers=ho).json()
    assert overview["active_listings_count"] == 2
    assert overview["farmers_count"] == 2

    cat = client.post(
        "/api/v1/owner/categories",
        headers=ho,
        json={"slug": "millets", "name_en": "Millets", "name_kn": "ಸಿರಿಧಾನ್ಯಗಳು"},
    )
    assert cat.status_code == 201

    resolved = client.patch(
        f"/api/v1/owner/support-tickets/{ticket_id}",
        headers=ho,
        json={"status": "resolved", "resolution_notes": "Coordinated with Mandya hub."},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
