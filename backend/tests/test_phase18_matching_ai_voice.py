from app.services.ai_crop_doctor import CropDoctorQuery, ExternalUnavailableAIProvider
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_smart_match_reason_deadline_and_alternatives(client):
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Match Buyer", role="consumer", email="match18@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}

    # Exact match returns match_reason and meets_deadline
    d1 = client.post(
        "/api/v1/consumer/demands",
        headers=hc,
        json={
            "product_name": "Tomatoes",
            "required_quantity": 10,
            "unit": "kg",
            "delivery_location": "Bengaluru",
            "required_delivery_date": "2027-01-15",
        },
    ).json()
    m1 = client.post(f"/api/v1/matching/demands/{d1['id']}/run", headers=hc).json()
    assert m1["smart_match"]["is_fully_matched"] is True
    alloc = m1["smart_match"]["allocations"][0]
    assert "Est." in alloc["match_reason"]
    assert alloc["meets_deadline"] is True

    # Non-existent product returns alternatives instead of empty dead-end
    d2 = client.post(
        "/api/v1/consumer/demands",
        headers=hc,
        json={
            "product_name": "Cardamom",
            "required_quantity": 5,
            "unit": "kg",
            "delivery_location": "Bengaluru",
        },
    ).json()
    m2 = client.post(f"/api/v1/matching/demands/{d2['id']}/run", headers=hc).json()
    assert m2["smart_match"]["is_fully_matched"] is False
    assert len(m2["alternatives"]) >= 1

    # Custom combination rejects split without explicit approval
    split_reject = client.post(
        "/api/v1/matching/confirm-to-cart",
        headers=hc,
        json={
            "demand_id": d1["id"],
            "accept_split_delivery": False,
            "items": [
                {"listing_id": l1["id"], "quantity": 5},
                {"listing_id": l2["id"], "quantity": 5},
            ],
        },
    )
    assert split_reject.status_code == 400


def test_ai_crop_doctor_unavailable_external_and_image_disclaimer(client):
    # Unauthenticated blocked
    assert (
        client.post("/api/v1/ai/crop-doctor", json={"crop_name": "Ragi", "question": "Yellow leaves?"}).status_code
        == 401
    )

    f_reg = register_user(client, full_name="Farmer AI", role="farmer", email="fai18@farm.in")
    hf = {"Authorization": f"Bearer {f_reg.json()['access_token']}"}

    res = client.post(
        "/api/v1/ai/crop-doctor",
        headers=hf,
        json={
            "crop_name": "Tomato",
            "question": "Yellow spots on leaves",
            "language": "en",
            "has_image": True,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["service_status"] == "local_advisory"
    assert body["is_external_ai_configured"] is False
    assert body["expert_referral_recommended"] is True
    assert "external vision model is not configured" in body["confidence_note"].lower()

    # External provider without API key returns honest unavailable status
    unavail = ExternalUnavailableAIProvider("gemini").analyze(
        CropDoctorQuery(crop_name="Tomato", question="Leaf curl?", language="kn", has_image=True)
    )
    assert unavail.service_status == "external_unavailable"
    assert unavail.is_external_ai_configured is False
    assert unavail.expert_referral_recommended is True
