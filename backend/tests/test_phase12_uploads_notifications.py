from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings

MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_product_image_upload_validation_and_serving(client):
    f = register_user(client, full_name="Farmer Upload", role="farmer", email="up@farm.in")
    c = register_user(client, full_name="Consumer", role="consumer", email="c_up@home.in")
    hf = {"Authorization": f"Bearer {f.json()['access_token']}"}
    hc = {"Authorization": f"Bearer {c.json()['access_token']}"}

    # Consumer cannot upload product images
    denied = client.post(
        "/api/v1/uploads/product-image",
        headers=hc,
        files={"file": ("test.png", MINIMAL_PNG, "image/png")},
    )
    assert denied.status_code == 403

    # Invalid file content rejected
    bad = client.post(
        "/api/v1/uploads/product-image",
        headers=hf,
        files={"file": ("fake.png", b"not-a-real-png", "image/png")},
    )
    assert bad.status_code == 400

    # Valid PNG upload succeeds and is servable
    ok = client.post(
        "/api/v1/uploads/product-image",
        headers=hf,
        files={"file": ("tomato.png", MINIMAL_PNG, "image/png")},
    )
    assert ok.status_code == 201
    url = ok.json()["url"]
    fetched = client.get(url)
    assert fetched.status_code == 200
    assert fetched.content == MINIMAL_PNG


def test_notification_mark_read(client):
    l1, _, h1, _ = _seed_two_farmer_listings(client)
    c = register_user(client, full_name="Buyer Note", role="consumer", email="bn@home.in")
    hc = {"Authorization": f"Bearer {c.json()['access_token']}"}

    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 2})
    client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    )

    notes = client.get("/api/v1/orders/notifications", headers=h1).json()
    assert len(notes) >= 1
    assert notes[0]["is_read"] is False

    read_res = client.patch(f"/api/v1/orders/notifications/{notes[0]['id']}/read", headers=h1)
    assert read_res.status_code == 200
    assert read_res.json()["is_read"] is True
