from app.core.security import hash_password
from app.models.order import ParentOrder, ParentOrderStatus
from app.models.user import AccountStatus, User, UserRole
from app.services.notifications import (
    BasePushProvider,
    SandboxEmailProvider,
    SandboxSMSProvider,
    dispatch_notification,
)
from tests.test_phase1_auth_rbac import register_user


class FailingPushProvider(BasePushProvider):
    def send_push(self, token: str, title: str, body: str):
        raise RuntimeError("Simulated Expo push outage")


def _create_owner_headers(client, db_session):
    owner = User(
        full_name="Owner 22",
        email="owner22@krishiconnect.in",
        password_hash=hash_password("OwnerPass123!"),
        role=UserRole.OWNER.value,
        status=AccountStatus.ACTIVE.value,
        is_verified=True,
    )
    db_session.add(owner)
    db_session.commit()
    tok = client.post(
        "/api/v1/auth/login",
        json={"identifier": "owner22@krishiconnect.in", "password": "OwnerPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_notification_preferences_dedupe_push_tokens_and_resilient_failure(client, db_session):
    c_reg = register_user(client, full_name="Pref User", role="consumer", email="pref22@home.in")
    hc = {"Authorization": f"Bearer {c_reg.json()['access_token']}"}
    uid = c_reg.json()["user"]["id"]

    # Register valid push token; invalid format rejected
    assert (
        client.post(
            "/api/v1/notifications/push-tokens",
            headers=hc,
            json={"expo_push_token": "invalid-token-format", "platform": "android"},
        ).status_code
        == 400
    )
    tok_res = client.post(
        "/api/v1/notifications/push-tokens",
        headers=hc,
        json={"expo_push_token": "ExponentPushToken[test-device-22]", "platform": "android"},
    )
    assert tok_res.status_code == 201

    # Disable farmtrust notifications
    prefs = client.put(
        "/api/v1/notifications/preferences",
        headers=hc,
        json={
            "orders_enabled": True,
            "payments_enabled": True,
            "delivery_enabled": True,
            "farmtrust_enabled": False,
            "subscriptions_enabled": True,
            "support_enabled": True,
            "push_enabled": True,
            "email_enabled": False,
            "sms_enabled": False,
        },
    )
    assert prefs.status_code == 200
    assert prefs.json()["farmtrust_enabled"] is False

    # FarmTrust notification skipped per preference
    skipped = dispatch_notification(
        db_session, user_id=uid, title="FT Update", message="Lot checked", category="farmtrust"
    )
    assert skipped is None

    # Deduplication prevents duplicate notifications
    n1 = dispatch_notification(
        db_session,
        user_id=uid,
        title="Order Placed",
        message="Order KC-1",
        category="orders",
        dedupe_key="order:kc-1:placed",
    )
    n2 = dispatch_notification(
        db_session,
        user_id=uid,
        title="Order Placed",
        message="Order KC-1",
        category="orders",
        dedupe_key="order:kc-1:placed",
    )
    assert n1 is not None and n2 is not None and n1.id == n2.id

    # External push outage does not raise exception; marks notification failed for retry
    n_fail = dispatch_notification(
        db_session,
        user_id=uid,
        title="Push Outage Test",
        message="Should survive",
        category="orders",
        push_provider=FailingPushProvider(),
    )
    db_session.commit()
    assert n_fail is not None
    assert n_fail.delivery_status == "failed"

    # Sandbox email & SMS adapters operate cleanly
    assert SandboxEmailProvider().send_email("a@b.in", "Hi", "Body")[0] is True
    assert SandboxSMSProvider().send_sms("+919000000000", "Hi")[0] is True


def test_support_ticket_statuses_and_order_messaging_privacy(client, db_session):
    ho = _create_owner_headers(client, db_session)
    c1 = register_user(client, full_name="Buyer One", role="consumer", email="b1_22@home.in")
    c2 = register_user(client, full_name="Outsider", role="consumer", email="b2_22@home.in")
    hc1 = {"Authorization": f"Bearer {c1.json()['access_token']}"}
    hc2 = {"Authorization": f"Bearer {c2.json()['access_token']}"}

    order = ParentOrder(
        order_number="KC-MSG22",
        buyer_id=c1.json()["user"]["id"],
        buyer_role="consumer",
        delivery_address="Bengaluru",
        items_subtotal=200.0,
        delivery_total=30.0,
        grand_total=230.0,
        status=ParentOrderStatus.PLACED.value,
    )
    db_session.add(order)
    db_session.commit()

    # Ticket with category/priority & invalid attachment rejected
    bad_ticket = client.post(
        "/api/v1/support/tickets",
        headers=hc1,
        json={
            "subject": "Bad attachment",
            "description": "Testing attachment validation",
            "attachment_url": "https://evil.example/script.exe",
        },
    )
    assert bad_ticket.status_code == 400

    ticket = client.post(
        "/api/v1/support/tickets",
        headers=hc1,
        json={
            "order_id": order.id,
            "category": "delivery",
            "priority": "high",
            "subject": "Late pickup",
            "description": "Need status update",
        },
    )
    assert ticket.status_code == 201
    tid = ticket.json()["id"]

    # Owner moves ticket to waiting_for_user and notifies buyer
    upd = client.patch(
        f"/api/v1/owner/support-tickets/{tid}",
        headers=ho,
        json={"status": "waiting_for_user", "resolution_notes": "Please confirm landmark"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "waiting_for_user"

    # Order messaging: buyer can send; outsider is blocked (403)
    msg = client.post(
        f"/api/v1/support/orders/{order.id}/messages",
        headers=hc1,
        json={"message": "Gate 2 near temple"},
    )
    assert msg.status_code == 201
    assert "email" not in msg.json() and "phone" not in msg.json()

    assert client.get(f"/api/v1/support/orders/{order.id}/messages", headers=hc2).status_code == 403
    assert (
        client.post(
            f"/api/v1/support/orders/{order.id}/messages",
            headers=hc2,
            json={"message": "Sneaky"},
        ).status_code
        == 403
    )
