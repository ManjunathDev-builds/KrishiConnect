from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_role_scoped_analytics_and_csv_export(client):
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Analytics Consumer", role="consumer", email="ac21@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}
    b_reg = register_user(client, full_name="Analytics B2B", role="business", email="ab21@b2b.in")
    hb = {"Authorization": f"Bearer {b_reg.json()['access_token']}"}
    d_reg = register_user(client, full_name="Analytics Driver", role="logistics", email="ad21@fleet.in")
    hd = {"Authorization": f"Bearer {d_reg.json()['access_token']}"}

    # Consumer buys 10 kg * ₹30 = ₹300 from Farmer 1 and completes delivery
    client.post("/api/v1/consumer/cart", headers=hc, json={"listing_id": l1["id"], "quantity": 10})
    order = client.post(
        "/api/v1/orders/checkout",
        headers=hc,
        json={"delivery_address": "Bengaluru", "urgency": "standard", "accept_split_delivery": True},
    ).json()
    sub_id = order["suborders"][0]["id"]

    client.post(f"/api/v1/orders/farmer/suborders/{sub_id}/respond", headers=h1, json={"action": "accept"})
    del_id = client.post(f"/api/v1/logistics/jobs/{sub_id}/claim", headers=hd, json={}).json()["id"]
    client.patch(f"/api/v1/logistics/deliveries/{del_id}/stage", headers=hd, json={"stage": "delivered"})

    # 1. Farmer analytics & CSV export
    fa = client.get("/api/v1/analytics/farmer", headers=h1)
    assert fa.status_code == 200
    f_data = fa.json()
    assert f_data["completed_orders"] == 1
    assert f_data["gross_sales_inr"] == 300.0
    assert f_data["commission_deducted_inr"] == 9.0
    assert f_data["net_earnings_inr"] == 291.0
    assert len(f_data["product_sales"]) == 1

    # Date filter in future excludes the order
    fa_empty = client.get("/api/v1/analytics/farmer?start_date=2099-01-01", headers=h1).json()
    assert fa_empty["completed_orders"] == 0

    csv_res = client.get("/api/v1/analytics/farmer/export", headers=h1)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "300.0" in csv_res.text

    # 2. Consumer analytics
    ca = client.get("/api/v1/analytics/consumer", headers=hc)
    assert ca.status_code == 200
    c_data = ca.json()
    assert c_data["completed_orders"] == 1
    assert c_data["total_spent_inr"] > 300.0
    assert len(c_data["top_farmers"]) == 1
    assert len(c_data["top_products"]) == 1

    # 3. Business analytics (with subscription)
    client.post(
        "/api/v1/business/subscription/subscribe-sandbox",
        headers=hb,
        json={"approved": True, "auto_renew": True, "billing_period": "monthly"},
    )
    ba = client.get("/api/v1/analytics/business", headers=hb)
    assert ba.status_code == 200
    assert ba.json()["subscription_status"] == "active_sandbox"

    # 4. Logistics analytics
    la = client.get("/api/v1/analytics/logistics", headers=hd)
    assert la.status_code == 200
    l_data = la.json()
    assert l_data["completed_deliveries"] == 1
    assert l_data["completion_rate_pct"] == 100.0
    assert l_data["total_earnings_inr"] > 0.0

    # 5. Cross-role isolation enforced
    assert client.get("/api/v1/analytics/farmer", headers=hc).status_code == 403
    assert client.get("/api/v1/analytics/consumer", headers=h1).status_code == 403
    assert client.get("/api/v1/analytics/business", headers=hc).status_code == 403
    assert client.get("/api/v1/analytics/logistics", headers=hb).status_code == 403
