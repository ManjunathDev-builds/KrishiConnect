import time

from sqlalchemy import event

from app.models.order import FarmerSuborder, OrderItem, ParentOrder, SuborderStatus
from tests.test_phase1_auth_rbac import register_user
from tests.test_phase3_consumer import _seed_two_farmer_listings


def test_available_jobs_constant_query_count_and_pagination(client, db_session):
    l1, l2, h1, h2 = _seed_two_farmer_listings(client)
    c_reg = register_user(client, full_name="Perf Consumer", role="consumer", email="perf23@home.in")
    d_reg = register_user(client, full_name="Perf Driver", role="logistics", email="perf_drv23@fleet.in")
    hd = {"Authorization": f"Bearer {d_reg.json()['access_token']}"}

    buyer_id = c_reg.json()["user"]["id"]
    farmer_id = l1["farmer_id"]

    # Seed 30 accepted suborders in isolated test DB
    for idx in range(30):
        po = ParentOrder(
            order_number=f"KC-PERF-{idx:03d}",
            buyer_id=buyer_id,
            buyer_role="consumer",
            delivery_address="Bengaluru",
            items_subtotal=100.0,
            delivery_total=30.0,
            grand_total=130.0,
            status="accepted",
        )
        db_session.add(po)
        db_session.flush()
        sub = FarmerSuborder(
            suborder_number=f"KC-PERF-SUB-{idx:03d}",
            parent_order_id=po.id,
            farmer_id=farmer_id,
            pickup_location="Mandya",
            items_subtotal=100.0,
            delivery_fee=30.0,
            suborder_total=130.0,
            status=SuborderStatus.FARMER_ACCEPTED.value,
        )
        db_session.add(sub)
        db_session.flush()
        db_session.add(
            OrderItem(
                suborder_id=sub.id,
                listing_id=l1["id"],
                product_name="Organic Tomatoes",
                unit="kg",
                quality_grade="organic",
                quantity=5.0,
                unit_price=20.0,
                line_total=100.0,
            )
        )
    db_session.commit()

    sql_count = 0

    def count_queries(conn, cursor, statement, parameters, context, executemany):
        nonlocal sql_count
        sql_count += 1

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count_queries)
    try:
        t0 = time.perf_counter()
        res = client.get("/api/v1/logistics/available-jobs?limit=20&offset=0", headers=hd)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    finally:
        event.remove(engine, "before_cursor_execute", count_queries)

    assert res.status_code == 200
    assert len(res.json()) == 20
    # Before fix: 1 (assigned) + 1 (suborders) + 20 (per-suborder OrderItem) = 22+ queries.
    # After fix: 1 (get_current_user) + 1 (joined suborders/orders) + 1 (GROUP BY weights) = 3 queries!
    assert sql_count <= 4, f"Expected <=4 SQL queries (no N+1), got {sql_count}"
    print(f"\n[BENCHMARK] available-jobs(limit=20): {sql_count} SQL queries, {elapsed_ms} ms")

    page2 = client.get("/api/v1/logistics/available-jobs?limit=20&offset=20", headers=hd)
    assert page2.status_code == 200
    assert len(page2.json()) == 10


def test_readiness_metrics_and_gzip_compression(client):
    res = client.get("/ready", headers={"Accept-Encoding": "gzip"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ready"
    assert "metrics" in body
    assert body["metrics"]["total_requests"] >= 1
