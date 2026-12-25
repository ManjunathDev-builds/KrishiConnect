from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.consumer import DemandRequest, DemandStatus
from app.models.finance import BusinessSubscription, LedgerEntryType
from app.models.product import ProductCategory
from app.models.user import BusinessProfile, User, UserRole
from app.schemas.consumer import DemandCreate, DemandOut
from app.schemas.matching import DemandMatchResponse
from app.services.finance import (
    calculate_subscription_expiry,
    evaluate_subscription_status,
    get_decimal_setting,
    record_ledger_entry,
)
from app.services.matching import run_demand_matching
from app.services.payments import get_payment_provider

router = APIRouter(
    prefix="/business",
    tags=["Business (B2B)"],
    dependencies=[Depends(require_roles(UserRole.BUSINESS.value))],
)


class BusinessProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    business_name: Optional[str] = None
    business_type: Optional[str] = None
    gstin: Optional[str] = None
    city: Optional[str] = None
    pincode: Optional[str] = None


class BusinessProfileUpdate(BaseModel):
    business_name: Optional[str] = Field(default=None, min_length=2, max_length=180)
    business_type: Optional[str] = Field(default=None, max_length=80)
    gstin: Optional[str] = Field(default=None, max_length=20)
    city: Optional[str] = Field(default=None, max_length=100)
    pincode: Optional[str] = Field(default=None, max_length=10)


@router.get("/profile", response_model=BusinessProfileOut)
def get_business_profile(
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> BusinessProfileOut:
    profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == current_user.id).first()
    if not profile:
        profile = BusinessProfile(user_id=current_user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return BusinessProfileOut.model_validate(profile)


@router.patch("/profile", response_model=BusinessProfileOut)
def update_business_profile(
    payload: BusinessProfileUpdate,
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> BusinessProfileOut:
    profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == current_user.id).first()
    if not profile:
        profile = BusinessProfile(user_id=current_user.id)
        db.add(profile)

    for field in ("business_name", "business_type", "gstin", "city", "pincode"):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val.strip())

    db.add(profile)
    db.commit()
    db.refresh(profile)
    return BusinessProfileOut.model_validate(profile)


@router.post("/demands", response_model=DemandOut, status_code=status.HTTP_201_CREATED)
def create_bulk_demand(
    payload: DemandCreate,
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> DemandOut:
    if payload.category_id:
        cat = db.get(ProductCategory, payload.category_id)
        if not cat or not cat.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid product category.")

    demand = DemandRequest(
        requester_id=current_user.id,
        requester_role=UserRole.BUSINESS.value,
        category_id=payload.category_id,
        product_name=payload.product_name.strip(),
        required_quantity=payload.required_quantity,
        unit=payload.unit,
        quality_grade=payload.quality_grade,
        max_budget=payload.max_budget,
        delivery_location=payload.delivery_location.strip(),
        required_delivery_date=payload.required_delivery_date,
        urgency=payload.urgency,
        preferred_farmer_id=payload.preferred_farmer_id,
        status=DemandStatus.OPEN.value,
    )
    db.add(demand)
    db.commit()
    db.refresh(demand)
    return DemandOut.model_validate(demand)


@router.get("/demands", response_model=List[DemandOut])
def list_bulk_demands(
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> List[DemandOut]:
    rows = (
        db.query(DemandRequest)
        .filter(DemandRequest.requester_id == current_user.id)
        .order_by(DemandRequest.created_at.desc())
        .all()
    )
    return [DemandOut.model_validate(r) for r in rows]


@router.post("/demands/{demand_id}/match", response_model=DemandMatchResponse)
def match_bulk_demand(
    demand_id: str,
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> DemandMatchResponse:
    demand = db.get(DemandRequest, demand_id)
    if not demand or demand.requester_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bulk demand not found.")
    return run_demand_matching(db, demand)


class BusinessSubscriptionPlanOut(BaseModel):
    plan_name: str = "B2B Pro Monthly"
    monthly_price_inr: float
    features: List[str]
    is_sandbox_mode: bool = True


class BusinessSubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    plan_name: str
    monthly_price_inr: float
    status: str
    auto_renew: bool
    started_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    days_remaining: Optional[int] = None
    requires_review: bool = False
    review_reason: Optional[str] = None


class BusinessSubscribeRequest(BaseModel):
    approved: bool = False
    auto_renew: bool = True
    billing_period: Literal["monthly", "annual"] = "monthly"


@router.get("/subscription/plan", response_model=BusinessSubscriptionPlanOut)
def get_business_subscription_plan(db: Session = Depends(get_db)) -> BusinessSubscriptionPlanOut:
    price = float(get_decimal_setting(db, "business_subscription_monthly_inr"))
    return BusinessSubscriptionPlanOut(
        monthly_price_inr=price,
        features=[
            "Bulk multi-farmer procurement",
            "Recurring supply schedules",
            "Consolidated B2B invoices",
            "Procurement analytics",
        ],
    )


def _to_business_sub_out(sub: BusinessSubscription) -> BusinessSubscriptionOut:
    meta = evaluate_subscription_status(sub)
    return BusinessSubscriptionOut(
        id=sub.id,
        user_id=sub.user_id,
        plan_name=sub.plan_name,
        monthly_price_inr=float(sub.monthly_price_inr),
        status=meta["effective_status"],
        auto_renew=sub.auto_renew,
        started_at=sub.started_at,
        expires_at=sub.expires_at,
        cancelled_at=sub.cancelled_at,
        days_remaining=meta["days_remaining"],
        requires_review=meta["requires_review"],
        review_reason=meta["review_reason"],
    )


@router.get("/subscription/me", response_model=Optional[BusinessSubscriptionOut])
def get_my_business_subscription(
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> Optional[BusinessSubscriptionOut]:
    sub = (
        db.query(BusinessSubscription)
        .filter(BusinessSubscription.user_id == current_user.id)
        .order_by(BusinessSubscription.started_at.desc())
        .first()
    )
    if not sub:
        return None
    meta = evaluate_subscription_status(sub)
    if sub.status == "active_sandbox" and meta["effective_status"] == "expired":
        sub.status = "expired"
        db.add(sub)
        db.commit()
        db.refresh(sub)
    return _to_business_sub_out(sub)


@router.post("/subscription/subscribe-sandbox", response_model=BusinessSubscriptionOut, status_code=status.HTTP_201_CREATED)
def subscribe_business_pro_sandbox(
    payload: BusinessSubscribeRequest,
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> BusinessSubscriptionOut:
    if not payload.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit customer approval is required before activating a paid subscription.",
        )

    existing = (
        db.query(BusinessSubscription)
        .filter(
            BusinessSubscription.user_id == current_user.id,
            BusinessSubscription.status == "active_sandbox",
        )
        .first()
    )
    if existing and existing.expires_at is not None:
        now = datetime.now(timezone.utc)
        exp = existing.expires_at if existing.expires_at.tzinfo else existing.expires_at.replace(tzinfo=timezone.utc)
        if exp > now:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Active B2B subscription already exists.")

    monthly_price = get_decimal_setting(db, "business_subscription_monthly_inr")
    price = (monthly_price * Decimal("12")).quantize(Decimal("0.01")) if payload.billing_period == "annual" else monthly_price
    plan_name = "B2B Pro Annual" if payload.billing_period == "annual" else "B2B Pro Monthly"
    provider = get_payment_provider()
    payment = provider.create_sandbox_charge(
        db,
        user_id=current_user.id,
        amount=float(price),
        purpose="business_subscription",
    )

    now = datetime.now(timezone.utc)
    sub = BusinessSubscription(
        user_id=current_user.id,
        plan_name=plan_name,
        monthly_price_inr=price,
        status="active_sandbox",
        auto_renew=payload.auto_renew,
        started_at=now,
        expires_at=calculate_subscription_expiry(now, payload.billing_period),
    )
    db.add(sub)
    db.flush()

    record_ledger_entry(
        db,
        entry_type=LedgerEntryType.SUBSCRIPTION_REVENUE.value,
        direction="credit",
        amount_inr=price,
        reference_type="subscription",
        reference_id=sub.id,
        user_id=current_user.id,
        idempotency_key=f"b2b_sub:{sub.id}:charge:{payment.provider_reference}",
        notes="B2B Pro Monthly subscription (sandbox)",
    )
    db.commit()
    db.refresh(sub)
    return _to_business_sub_out(sub)


@router.post("/subscription/renew-sandbox", response_model=BusinessSubscriptionOut)
def renew_business_subscription_sandbox(
    payload: BusinessSubscribeRequest,
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> BusinessSubscriptionOut:
    if not payload.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit customer approval is required to renew a subscription.",
        )

    sub = (
        db.query(BusinessSubscription)
        .filter(BusinessSubscription.user_id == current_user.id)
        .order_by(BusinessSubscription.started_at.desc())
        .first()
    )
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No existing B2B subscription to renew.")

    monthly_price = get_decimal_setting(db, "business_subscription_monthly_inr")
    price = (monthly_price * Decimal("12")).quantize(Decimal("0.01")) if payload.billing_period == "annual" else monthly_price
    plan_name = "B2B Pro Annual" if payload.billing_period == "annual" else "B2B Pro Monthly"
    provider = get_payment_provider()
    payment = provider.create_sandbox_charge(
        db,
        user_id=current_user.id,
        amount=float(price),
        purpose="business_subscription_renewal",
    )

    now = datetime.now(timezone.utc)
    if sub.expires_at is not None and sub.status == "active_sandbox":
        exp = sub.expires_at if sub.expires_at.tzinfo else sub.expires_at.replace(tzinfo=timezone.utc)
        anchor = exp if exp > now else now
    else:
        anchor = now

    sub.plan_name = plan_name
    sub.monthly_price_inr = price
    sub.status = "active_sandbox"
    sub.auto_renew = payload.auto_renew
    sub.cancelled_at = None
    if sub.started_at is None:
        sub.started_at = now
    sub.expires_at = calculate_subscription_expiry(anchor, payload.billing_period)
    db.add(sub)
    db.flush()

    record_ledger_entry(
        db,
        entry_type=LedgerEntryType.SUBSCRIPTION_REVENUE.value,
        direction="credit",
        amount_inr=price,
        reference_type="subscription",
        reference_id=sub.id,
        user_id=current_user.id,
        idempotency_key=f"b2b_sub:{sub.id}:renew:{payment.provider_reference}",
        notes=f"{plan_name} renewal (sandbox)",
    )
    db.commit()
    db.refresh(sub)
    return _to_business_sub_out(sub)


@router.post("/subscription/cancel", response_model=BusinessSubscriptionOut)
def cancel_business_subscription(
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> BusinessSubscriptionOut:
    sub = (
        db.query(BusinessSubscription)
        .filter(
            BusinessSubscription.user_id == current_user.id,
            BusinessSubscription.status == "active_sandbox",
        )
        .first()
    )
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active B2B subscription found.")

    sub.status = "cancelled"
    sub.auto_renew = False
    sub.cancelled_at = datetime.now(timezone.utc)
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return _to_business_sub_out(sub)
