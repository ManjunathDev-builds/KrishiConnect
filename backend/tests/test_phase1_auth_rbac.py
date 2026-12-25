from app.core.security import hash_password
from app.models.user import AccountStatus, FarmerProfile, User, UserRole


def register_user(client, *, full_name: str, role: str, email: str | None = None, phone: str | None = None, password: str = "StrongPass123!"):
    payload = {
        "full_name": full_name,
        "role": role,
        "password": password,
        "preferred_language": "kn" if role == "farmer" else "en",
        "district": "Mandya",
    }
    if email:
        payload["email"] = email
    if phone:
        payload["phone"] = phone
    return client.post("/api/v1/auth/register", json=payload)


def test_health_check(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_public_registration_and_profile_creation(client, db_session):
    res = register_user(client, full_name="Ramesh Gowda", role="farmer", phone="+919876543210")
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["user"]["role"] == "farmer"
    assert data["user"]["phone"] == "+919876543210"
    assert "access_token" in data
    assert "refresh_token" in data

    profile = db_session.query(FarmerProfile).filter(FarmerProfile.user_id == data["user"]["id"]).first()
    assert profile is not None
    assert profile.district == "Mandya"


def test_cannot_self_register_as_owner(client):
    res = register_user(client, full_name="Fake Admin", role="owner", email="fake@example.com")
    assert res.status_code == 422


def test_login_and_refresh_flow(client):
    reg = register_user(client, full_name="Anita Rao", role="consumer", email="anita@example.com")
    assert reg.status_code == 201

    login_res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "anita@example.com", "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()

    me_res = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "anita@example.com"

    refresh_res = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh_res.status_code == 200
    assert "access_token" in refresh_res.json()


def test_non_owner_blocked_from_owner_routes(client):
    for role in ("farmer", "consumer", "business", "logistics"):
        res = register_user(client, full_name=f"Test {role}", role=role, email=f"{role}@example.com")
        assert res.status_code == 201
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        assert client.get("/api/v1/owner/overview", headers=headers).status_code == 403
        assert client.get("/api/v1/owner/users", headers=headers).status_code == 403
        assert client.get("/api/v1/owner/audit-logs", headers=headers).status_code == 403


def test_owner_workflow_and_audit_logs(client, db_session):
    farmer_res = register_user(client, full_name="Suresh", role="farmer", email="suresh@farm.in")
    assert farmer_res.status_code == 201
    farmer_id = farmer_res.json()["user"]["id"]

    # Create owner directly in DB (simulating CLI bootstrap)
    owner = User(
        full_name="Platform Owner",
        email="owner@krishiconnect.in",
        password_hash=hash_password("OwnerSecret123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner@krishiconnect.in", "password": "OwnerSecret123!"},
    )
    assert login_res.status_code == 200
    owner_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    overview = client.get("/api/v1/owner/overview", headers=owner_headers)
    assert overview.status_code == 200
    assert overview.json()["farmers_count"] == 1
    assert overview.json()["owners_count"] == 1

    suspend_res = client.patch(
        f"/api/v1/owner/users/{farmer_id}/status",
        headers=owner_headers,
        json={"status": "suspended", "reason": "Test suspension"},
    )
    assert suspend_res.status_code == 200
    assert suspend_res.json()["status"] == "suspended"

    # Suspended farmer cannot log in
    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"identifier": "suresh@farm.in", "password": "StrongPass123!"},
    )
    assert blocked_login.status_code == 403

    # Audit log recorded
    logs = client.get("/api/v1/owner/audit-logs", headers=owner_headers)
    assert logs.status_code == 200
    assert any(log["action"] == "owner.user_status_updated" for log in logs.json())
