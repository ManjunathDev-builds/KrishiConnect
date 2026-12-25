"""Provider-abstracted payment service (Sandbox mode by default).

Never stores card numbers, CVVs, UPI PINs, or banking credentials.
Live payment gateways must only be enabled after provider configuration and security review.
"""
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.revenue import PaymentRecord, PremiumMembership


def compute_premium_delivery_discount(db: Session, user_id: str, delivery_total: float) -> float:
    """Return eligible Consumer Premium delivery discount (never exceeds cap or delivery_total)."""
    if delivery_total <= 0:
        return 0.0
    membership = (
        db.query(PremiumMembership)
        .filter(
            PremiumMembership.user_id == user_id,
            PremiumMembership.status == "active_sandbox",
        )
        .order_by(PremiumMembership.expires_at.desc())
        .first()
    )
    if not membership:
        return 0.0

    now = datetime.now(timezone.utc)
    expires = membership.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        return 0.0

    raw = round(delivery_total * (membership.discount_pct / 100.0), 2)
    return round(min(raw, membership.discount_cap_per_order, delivery_total), 2)


class BasePaymentProvider(ABC):
    @abstractmethod
    def create_sandbox_charge(
        self, db: Session, *, user_id: str, amount: float, purpose: str, order_id: str | None = None
    ) -> PaymentRecord:
        ...


class SandboxPaymentProvider(BasePaymentProvider):
    def create_sandbox_charge(
        self, db: Session, *, user_id: str, amount: float, purpose: str, order_id: str | None = None
    ) -> PaymentRecord:
        ref = f"SBX-{uuid.uuid4().hex[:12].upper()}"
        record = PaymentRecord(
            order_id=order_id,
            user_id=user_id,
            purpose=purpose,
            provider="sandbox",
            provider_reference=ref,
            amount=round(amount, 2),
            currency="INR",
            status="captured_sandbox",
        )
        db.add(record)
        return record


def get_payment_provider() -> BasePaymentProvider:
    return SandboxPaymentProvider()
