from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.audit import PlatformSetting
from app.models.finance import LedgerEntryType
from app.models.revenue import PremiumMembership
from app.models.user import User, UserRole
from app.services.finance import record_ledger_entry
from app.services.payments import get_payment_provider

router = APIRouter(prefix="/premium", tags=["Consumer Premium"])


class PremiumPlanConfigOut(BaseModel):
    annual_price_inr: float
    delivery_discount_pct: float
    delivery_discount_cap_inr: float
    is_sandbox_mode: bool = True
    eligibility_note: str


class PremiumMembershipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    status: str
    annual_price: float
    discount_pct: float
    discount_cap_per_order: float
    started_at: datetime
    expires_at: datetime


def _get_plan_config(db: Session) -> PremiumPlanConfigOut:
    def _num(key: str, default: float) -> float:
        row = db.get(PlatformSetting, key)
        if row:
            try:
                return float(row.value)
            except ValueError:
                return default
        return default

    price = _num("premium_annual_price_inr", 499.0)
    pct = _num("premium_delivery_discount_pct", 10.0)
    cap = _num("premium_delivery_discount_cap_inr", 50.0)
    return PremiumPlanConfigOut(
        annual_price_inr=price,
        delivery_discount_pct=pct,
        delivery_discount_cap_inr=cap,
        is_sandbox_mode=True,
        eligibility_note=f"Applies {pct:.0f}% off eligible delivery charges, capped at ₹{cap:.0f} per order.",
    )


@router.get("/plan", response_model=PremiumPlanConfigOut)
def get_premium_plan(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PremiumPlanConfigOut:
    return _get_plan_config(db)


@router.get("/me", response_model=Optional[PremiumMembershipOut])
def get_my_membership(
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value)),
    db: Session = Depends(get_db),
) -> Optional[PremiumMembershipOut]:
    membership = (
        db.query(PremiumMembership)
        .filter(
            PremiumMembership.user_id == current_user.id,
            PremiumMembership.status == "active_sandbox",
        )
        .order_by(PremiumMembership.expires_at.desc())
        .first()
    )
    if not membership:
        return None
    return PremiumMembershipOut.model_validate(membership)


@router.post("/subscribe-sandbox", response_model=PremiumMembershipOut, status_code=status.HTTP_201_CREATED)
def subscribe_sandbox_premium(
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value)),
    db: Session = Depends(get_db),
) -> PremiumMembershipOut:
    existing = (
        db.query(PremiumMembership)
        .filter(
            PremiumMembership.user_id == current_user.id,
            PremiumMembership.status == "active_sandbox",
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an active Consumer Premium membership.",
        )

    plan = _get_plan_config(db)
    provider = get_payment_provider()
    payment = provider.create_sandbox_charge(
        db,
        user_id=current_user.id,
        amount=plan.annual_price_inr,
        purpose="consumer_premium",
    )

    now = datetime.now(timezone.utc)
    membership = PremiumMembership(
        user_id=current_user.id,
        status="active_sandbox",
        annual_price=plan.annual_price_inr,
        discount_pct=plan.delivery_discount_pct,
        discount_cap_per_order=plan.delivery_discount_cap_inr,
        started_at=now,
        expires_at=now + timedelta(days=365),
    )
    db.add(membership)
    db.flush()
    record_ledger_entry(
        db,
        entry_type=LedgerEntryType.SUBSCRIPTION_REVENUE.value,
        direction="credit",
        amount_inr=plan.annual_price_inr,
        reference_type="subscription",
        reference_id=membership.id,
        user_id=current_user.id,
        idempotency_key=f"consumer_prem:{membership.id}:{payment.provider_reference}",
        notes="Consumer Premium annual membership (sandbox)",
    )
    db.commit()
    db.refresh(membership)
    return PremiumMembershipOut.model_validate(membership)
