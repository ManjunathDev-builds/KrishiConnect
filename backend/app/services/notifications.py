"""Notification dispatch, preferences, and Email/SMS/Expo Push provider adapters (test/sandbox safe)."""
import logging
from abc import ABC, abstractmethod
from typing import Optional

from sqlalchemy.orm import Session

from app.models.order import Notification
from app.models.support import DevicePushToken, NotificationPreference

logger = logging.getLogger("krishiconnect.notifications")


class BaseEmailProvider(ABC):
    @abstractmethod
    def send_email(self, to_email: str, subject: str, body: str) -> tuple[bool, Optional[str]]:
        ...


class SandboxEmailProvider(BaseEmailProvider):
    def send_email(self, to_email: str, subject: str, body: str) -> tuple[bool, Optional[str]]:
        logger.info("[SANDBOX EMAIL] to=%s subject=%s", to_email, subject)
        return True, None


class BaseSMSProvider(ABC):
    @abstractmethod
    def send_sms(self, phone: str, message: str) -> tuple[bool, Optional[str]]:
        ...


class SandboxSMSProvider(BaseSMSProvider):
    def send_sms(self, phone: str, message: str) -> tuple[bool, Optional[str]]:
        logger.info("[SANDBOX SMS] to=%s", phone)
        return True, None


class BasePushProvider(ABC):
    @abstractmethod
    def send_push(self, token: str, title: str, body: str) -> tuple[bool, Optional[str]]:
        ...


class SandboxExpoPushProvider(BasePushProvider):
    def send_push(self, token: str, title: str, body: str) -> tuple[bool, Optional[str]]:
        if not token.startswith("ExponentPushToken["):
            return False, "Invalid Expo push token format"
        logger.info("[SANDBOX EXPO PUSH] token=%s title=%s", token[:24], title)
        return True, None


def get_email_provider() -> BaseEmailProvider:
    return SandboxEmailProvider()


def get_sms_provider() -> BaseSMSProvider:
    return SandboxSMSProvider()


def get_push_provider() -> BasePushProvider:
    return SandboxExpoPushProvider()


def is_category_enabled(prefs: Optional[NotificationPreference], category: str) -> bool:
    if not prefs:
        return True
    mapping = {
        "orders": prefs.orders_enabled,
        "payments": prefs.payments_enabled,
        "delivery": prefs.delivery_enabled,
        "farmtrust": prefs.farmtrust_enabled,
        "subscriptions": prefs.subscriptions_enabled,
        "support": prefs.support_enabled,
    }
    return mapping.get(category, True)


def dispatch_notification(
    db: Session,
    *,
    user_id: str,
    title: str,
    message: str,
    category: str = "orders",
    dedupe_key: Optional[str] = None,
    push_provider: Optional[BasePushProvider] = None,
) -> Optional[Notification]:
    """Create an in-app notification respecting user preferences and deduplication.

    External push/email/SMS failures are caught and recorded without failing the caller's transaction.
    """
    if dedupe_key:
        for obj in db.new:
            if isinstance(obj, Notification) and obj.dedupe_key == dedupe_key:
                return obj
        existing = db.query(Notification).filter(Notification.dedupe_key == dedupe_key).first()
        if existing:
            return existing

    prefs = db.get(NotificationPreference, user_id)
    if not is_category_enabled(prefs, category):
        return None

    note = Notification(
        user_id=user_id,
        title=title,
        message=message,
        category=category,
        dedupe_key=dedupe_key,
        delivery_status="sent",
        retry_count=0,
    )

    if prefs and prefs.push_enabled:
        tokens = (
            db.query(DevicePushToken)
            .filter(DevicePushToken.user_id == user_id, DevicePushToken.is_active.is_(True))
            .all()
        )
        provider = push_provider or get_push_provider()
        for t in tokens:
            try:
                ok, err = provider.send_push(t.expo_push_token, title, message)
                if not ok:
                    note.delivery_status = "failed"
                    note.last_error = err or "Push delivery failed"
                    if err and "Invalid" in err:
                        t.is_active = False
                        db.add(t)
            except Exception as exc:
                note.delivery_status = "failed"
                note.last_error = str(exc)[:250]

    db.add(note)
    db.flush()
    return note
