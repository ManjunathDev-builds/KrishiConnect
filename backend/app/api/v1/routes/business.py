from datetime import datetime, timedelta, timezone
from typing import List, Optional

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
from app.services.finance import get_decimal_setting, record_ledger_entry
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
    started_at: datetime
    expires_at: datetime
    cancelled_at: Optional[datetime] = None


class BusinessSubscribeRequest(BaseModel):
    approved: bool = False
    auto_renew: bool = True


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


@router.get("/subscription/me", response_model=Optional[BusinessSubscriptionOut])
def get_my_business_subscription(
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> Optional[BusinessSubscriptionOut]:
    sub = (
        db.query(BusinessSubscription)
        .filter(BusinessSubscription.user_id == current_user.id)
        .order_by(BusinessSubscription.expires_at.desc())
        .first()
    )
    if not sub:
        return None
    now = datetime.now(timezone.utc)
    exp = sub.expires_at if sub.expires_at.tzinfo else sub.expires_at.replace(tzinfo=timezone.utc)
    if sub.status == "active_sandbox" and exp <= now:
        sub.status = "expired"
        db.add(sub)
        db.commit()
        db.refresh(sub)
    return BusinessSubscriptionOut.model_validate(sub)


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
    if existing:
        now = datetime.now(timezone.utc)
        exp = existing.expires_at if existing.expires_at.tzinfo else existing.expires_at.replace(tzinfo=timezone.utc)
        if exp > now:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Active B2B subscription already exists.")

    price = get_decimal_setting(db, "business_subscription_monthly_inr")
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
        plan_name="B2B Pro Monthly",
        monthly_price_inr=price,
        status="active_sandbox",
        auto_renew=payload.auto_renew,
        started_at=now,
        expires_at=now + timedelta(days=30),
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
    return BusinessSubscriptionOut.model_validate(sub)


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
    return BusinessSubscriptionOut.model_validate(sub)
