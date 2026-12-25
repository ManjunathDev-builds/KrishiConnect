from tests.test_phase1_auth_rbac import register_user


def test_ai_crop_doctor_multilingual_and_disclaimer(client):
    f = register_user(client, full_name="Mahesh", role="farmer", email="mahesh@farm.in")
    hf = {"Authorization": f"Bearer {f.json()['access_token']}"}

    en_res = client.post(
        "/api/v1/ai/crop-doctor",
        headers=hf,
        json={
            "crop_name": "Tomato",
            "question": "My tomato leaves have yellow spots and blight",
            "language": "en",
        },
    )
    assert en_res.status_code == 200
    en_data = en_res.json()
    assert "uncertainty" in en_data["disclaimer"].lower()
    assert en_data["is_external_ai_configured"] is False
    assert len(en_data["preventive_steps"]) >= 2

    kn_res = client.post(
        "/api/v1/ai/crop-doctor",
        headers=hf,
        json={
            "crop_name": "ಟೊಮೆಟೊ",
            "question": "Whitefly pest on leaves",
            "language": "kn",
        },
    )
    assert kn_res.status_code == 200
    assert kn_res.json()["language"] == "kn"
    assert "KVK" in kn_res.json()["disclaimer"]
