import csv
import io
import json
from collections import defaultdict
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.audit import AuditLog, PlatformSetting
from app.models.farmtrust import FarmTrustVerification
from app.models.finance import (
    BusinessSubscription,
    FinancialLedgerEntry,
    FinancialSettingHistory,
    LedgerEntryType,
)
from app.models.logistics import Delivery
from app.models.order import ParentOrder, ParentOrderStatus
from app.models.product import FarmerListing, FarmTrustStatus, ListingStatus, ProductCategory
from app.models.privacy import AccountDeletionRequest
from app.models.revenue import Review
from app.models.support import SupportTicket
from app.models.user import BusinessProfile, User, UserRole
from app.services.finance import DEFAULT_FINANCIAL_SETTINGS, evaluate_subscription_status, q2
from app.services.notifications import dispatch_notification
from app.schemas.auth import UserPublic
from app.schemas.farmer import ProductCategoryOut
from app.schemas.owner import (
    AuditLogOut,
    CategoryCreate,
    OwnerUserStatusUpdate,
    PlatformOverviewOut,
    PlatformSettingOut,
    PlatformSettingUpdate,
    SupportTicketOut,
    SupportTicketUpdate,
)

router = APIRouter(
    prefix="/owner",
    tags=["Owner (Super Admin)"],
    dependencies=[Depends(require_roles(UserRole.OWNER.value))],
)


@router.get("/overview", response_model=PlatformOverviewOut)
def get_platform_overview(db: Session = Depends(get_db)) -> PlatformOverviewOut:
    counts = dict(db.query(User.role, func.count(User.id)).group_by(User.role).all())
    total = sum(counts.values())

    active_listings = (
        db.query(func.count(FarmerListing.id))
        .filter(FarmerListing.listing_status == ListingStatus.ACTIVE.value)
        .scalar()
        or 0
    )
    total_orders = db.query(func.count(ParentOrder.id)).scalar() or 0
    gmv = db.query(func.coalesce(func.sum(ParentOrder.grand_total), 0.0)).scalar() or 0.0
    active_deliveries = (
        db.query(func.count(Delivery.id)).filter(Delivery.stage != "delivered").scalar() or 0
    )
    pending_farmtrust = (
        db.query(func.count(FarmTrustVerification.id))
        .filter(
            FarmTrustVerification.status.in_(
                [FarmTrustStatus.VERIFICATION_REQUESTED.value, FarmTrustStatus.UNDER_INSPECTION.value]
            )
        )
        .scalar()
        or 0
    )

    return PlatformOverviewOut(
        total_users=total,
        farmers_count=counts.get(UserRole.FARMER.value, 0),
        consumers_count=counts.get(UserRole.CONSUMER.value, 0),
        businesses_count=counts.get(UserRole.BUSINESS.value, 0),
        logistics_count=counts.get(UserRole.LOGISTICS.value, 0),
        owners_count=counts.get(UserRole.OWNER.value, 0),
        active_listings_count=int(active_listings),
        total_orders_count=int(total_orders),
        gmv_inr=round(float(gmv), 2),
        active_deliveries_count=int(active_deliveries),
        pending_farmtrust_count=int(pending_farmtrust),
    )


@router.get("/users", response_model=List[UserPublic])
def list_users(
    role: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> List[UserPublic]:
    query = db.query(User)
    if role:
        query = query.filter(User.role == role)
    users = query.order_by(User.created_at.desc()).offset(offset).limit(limit).all()
    return [UserPublic.model_validate(u) for u in users]


@router.patch("/users/{user_id}/status", response_model=UserPublic)
def update_user_status(
    user_id: str,
    payload: OwnerUserStatusUpdate,
    owner: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> UserPublic:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if target.id == owner.id and payload.status == "suspended":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Owner cannot suspend their own account.",
        )

    previous_status = target.status
    target.status = payload.status
    if payload.is_verified is not None:
        target.is_verified = payload.is_verified

    audit = AuditLog(
        actor_id=owner.id,
        action="owner.user_status_updated",
        target_type="user",
        target_id=target.id,
        details=json.dumps(
            {
                "previous_status": previous_status,
                "new_status": payload.status,
                "is_verified": target.is_verified,
                "reason": payload.reason,
            }
        ),
    )
    db.add(target)
    db.add(audit)
    db.commit()
    db.refresh(target)
    return UserPublic.model_validate(target)


@router.post("/categories", response_model=ProductCategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    owner: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> ProductCategoryOut:
    existing = db.query(ProductCategory).filter(ProductCategory.slug == payload.slug).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category slug already exists.")
    cat = ProductCategory(**payload.model_dump())
    db.add(cat)
    db.add(
        AuditLog(
            actor_id=owner.id,
            action="owner.category_created",
            target_type="product_category",
            target_id=payload.slug,
        )
    )
    db.commit()
    db.refresh(cat)
    return ProductCategoryOut.model_validate(cat)


@router.get("/settings", response_model=List[PlatformSettingOut])
def list_settings(db: Session = Depends(get_db)) -> List[PlatformSettingOut]:
    rows = db.query(PlatformSetting).order_by(PlatformSetting.key.asc()).all()
    return [PlatformSettingOut.model_validate(r) for r in rows]


@router.put("/settings/{key}", response_model=PlatformSettingOut)
def upsert_setting(
    key: str,
    payload: PlatformSettingUpdate,
    owner: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> PlatformSettingOut:
    setting = db.get(PlatformSetting, key)
    old_value = setting.value if setting else DEFAULT_FINANCIAL_SETTINGS.get(key)
    if setting is None:
        setting = PlatformSetting(
            key=key,
            value=payload.value,
            description=payload.description,
            updated_by=owner.id,
        )
    else:
        setting.value = payload.value
        if payload.description is not None:
            setting.description = payload.description
        setting.updated_by = owner.id

    db.add(
        FinancialSettingHistory(
            setting_key=key,
            old_value=old_value,
            new_value=payload.value,
            effective_from=datetime.now(timezone.utc),
            changed_by=owner.id,
        )
    )
    audit = AuditLog(
        actor_id=owner.id,
        action="owner.setting_updated",
        target_type="platform_setting",
        target_id=key,
        details=json.dumps({"old_value": old_value, "value": payload.value}),
    )
    db.add(setting)
    db.add(audit)
    db.commit()
    db.refresh(setting)
    return PlatformSettingOut.model_validate(setting)


@router.get("/support-tickets", response_model=List[SupportTicketOut])
def list_all_support_tickets(db: Session = Depends(get_db)) -> List[SupportTicketOut]:
    rows = db.query(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(100).all()
    return [SupportTicketOut.model_validate(r) for r in rows]


@router.patch("/support-tickets/{ticket_id}", response_model=SupportTicketOut)
def update_support_ticket(
    ticket_id: str,
    payload: SupportTicketUpdate,
    owner: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> SupportTicketOut:
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found.")
    ticket.status = payload.status
    if payload.assigned_to is not None:
        ticket.assigned_to = payload.assigned_to
    if payload.resolution_notes is not None:
        ticket.resolution_notes = payload.resolution_notes
    db.add(ticket)
    dispatch_notification(
        db,
        user_id=ticket.user_id,
        title=f"Support Ticket {payload.status.replace('_', ' ').title()}",
        message=f"Ticket '{ticket.subject}': {payload.resolution_notes or 'Status updated.'}",
        category="support",
    )
    db.add(
        AuditLog(
            actor_id=owner.id,
            action="owner.support_ticket_updated",
            target_type="support_ticket",
            target_id=ticket.id,
            details=json.dumps({"status": payload.status, "assigned_to": ticket.assigned_to}),
        )
    )
    db.commit()
    db.refresh(ticket)
    return SupportTicketOut.model_validate(ticket)


@router.get("/audit-logs", response_model=List[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[AuditLogOut]:
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [AuditLogOut.model_validate(log) for log in logs]


class MonthlySummaryOut(BaseModel):
    month: str
    gmv_inr: float
    platform_revenue_inr: float
    variable_costs_inr: float
    refunds_inr: float


class FinancialSummaryOut(BaseModel):
    total_gmv_inr: float
    completed_orders_count: int
    gross_commission_inr: float
    commission_reversals_inr: float
    net_commission_revenue_inr: float
    subscription_revenue_inr: float
    farmtrust_revenue_inr: float
    service_fee_revenue_inr: float
    total_platform_revenue_inr: float
    customer_delivery_collections_inr: float
    logistics_partner_payouts_inr: float
    farmer_payables_inr: float
    refunds_inr: float
    variable_costs_inr: float
    contribution_per_order_inr: float
    monthly_breakdown: List[MonthlySummaryOut]


class LedgerEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    entry_type: str
    direction: str
    amount_inr: float
    rate_snapshot: Optional[float] = None
    reference_type: str
    reference_id: str
    parent_order_id: Optional[str] = None
    suborder_id: Optional[str] = None
    user_id: Optional[str] = None
    is_reversal: bool
    notes: Optional[str] = None
    created_at: datetime


class SettingHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    setting_key: str
    old_value: Optional[str] = None
    new_value: str
    effective_from: datetime
    changed_by: Optional[str] = None
    changed_at: datetime


def _filter_ledger_query(
    db: Session,
    start_date: Optional[date],
    end_date: Optional[date],
    entry_type: Optional[str] = None,
):
    query = db.query(FinancialLedgerEntry)
    if start_date:
        query = query.filter(FinancialLedgerEntry.created_at >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
    if end_date:
        query = query.filter(FinancialLedgerEntry.created_at <= datetime.combine(end_date, time.max, tzinfo=timezone.utc))
    if entry_type:
        query = query.filter(FinancialLedgerEntry.entry_type == entry_type)
    return query


@router.get("/financials/summary", response_model=FinancialSummaryOut)
def get_financial_summary(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
) -> FinancialSummaryOut:
    entries = _filter_ledger_query(db, start_date, end_date).all()

    totals: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    monthly: Dict[str, Dict[str, Decimal]] = defaultdict(
        lambda: {
            "gmv": Decimal("0.00"),
            "rev": Decimal("0.00"),
            "cost": Decimal("0.00"),
            "refund": Decimal("0.00"),
        }
    )

    for e in entries:
        amt = Decimal(str(e.amount_inr))
        totals[e.entry_type] += amt
        month_key = e.created_at.strftime("%Y-%m")
        if e.entry_type == LedgerEntryType.PRODUCT_GMV.value:
            monthly[month_key]["gmv"] += amt
        elif e.entry_type in (
            LedgerEntryType.FARMER_COMMISSION.value,
            LedgerEntryType.SUBSCRIPTION_REVENUE.value,
            LedgerEntryType.FARMTRUST_REVENUE.value,
            LedgerEntryType.PLATFORM_SERVICE_FEE.value,
        ):
            monthly[month_key]["rev"] += amt
        elif e.entry_type == LedgerEntryType.COMMISSION_REVERSAL.value:
            monthly[month_key]["rev"] -= amt
        elif e.entry_type == LedgerEntryType.PAYMENT_PROCESSING_COST.value:
            monthly[month_key]["cost"] += amt
        elif e.entry_type == LedgerEntryType.REFUND.value:
            monthly[month_key]["refund"] += amt

    orders_q = db.query(func.count(ParentOrder.id)).filter(ParentOrder.status == ParentOrderStatus.COMPLETED.value)
    if start_date:
        orders_q = orders_q.filter(ParentOrder.created_at >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
    if end_date:
        orders_q = orders_q.filter(ParentOrder.created_at <= datetime.combine(end_date, time.max, tzinfo=timezone.utc))
    completed_orders = int(orders_q.scalar() or 0)

    gross_comm = totals[LedgerEntryType.FARMER_COMMISSION.value]
    comm_rev = totals[LedgerEntryType.COMMISSION_REVERSAL.value]
    net_comm = max(Decimal("0.00"), gross_comm - comm_rev)
    sub_rev = totals[LedgerEntryType.SUBSCRIPTION_REVENUE.value]
    ft_rev = totals[LedgerEntryType.FARMTRUST_REVENUE.value]
    svc_rev = totals[LedgerEntryType.PLATFORM_SERVICE_FEE.value]
    total_plat_rev = net_comm + sub_rev + ft_rev + svc_rev
    var_costs = totals[LedgerEntryType.PAYMENT_PROCESSING_COST.value]

    contrib = (
        float(q2((total_plat_rev - var_costs) / Decimal(completed_orders)))
        if completed_orders > 0
        else 0.0
    )

    breakdown = [
        MonthlySummaryOut(
            month=m,
            gmv_inr=float(q2(vals["gmv"])),
            platform_revenue_inr=float(q2(vals["rev"])),
            variable_costs_inr=float(q2(vals["cost"])),
            refunds_inr=float(q2(vals["refund"])),
        )
        for m, vals in sorted(monthly.items())
    ]

    return FinancialSummaryOut(
        total_gmv_inr=float(q2(totals[LedgerEntryType.PRODUCT_GMV.value])),
        completed_orders_count=completed_orders,
        gross_commission_inr=float(q2(gross_comm)),
        commission_reversals_inr=float(q2(comm_rev)),
        net_commission_revenue_inr=float(q2(net_comm)),
        subscription_revenue_inr=float(q2(sub_rev)),
        farmtrust_revenue_inr=float(q2(ft_rev)),
        service_fee_revenue_inr=float(q2(svc_rev)),
        total_platform_revenue_inr=float(q2(total_plat_rev)),
        customer_delivery_collections_inr=float(q2(totals[LedgerEntryType.DELIVERY_COLLECTION.value])),
        logistics_partner_payouts_inr=float(q2(totals[LedgerEntryType.LOGISTICS_PAYOUT.value])),
        farmer_payables_inr=float(q2(totals[LedgerEntryType.FARMER_PAYABLE.value])),
        refunds_inr=float(q2(totals[LedgerEntryType.REFUND.value])),
        variable_costs_inr=float(q2(var_costs)),
        contribution_per_order_inr=contrib,
        monthly_breakdown=breakdown,
    )


@router.get("/financials/ledger", response_model=List[LedgerEntryOut])
def list_financial_ledger(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    entry_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> List[LedgerEntryOut]:
    rows = (
        _filter_ledger_query(db, start_date, end_date, entry_type)
        .order_by(FinancialLedgerEntry.created_at.desc())
        .limit(limit)
        .all()
    )
    return [LedgerEntryOut.model_validate(r) for r in rows]


@router.get("/financials/export")
def export_financial_reconciliation_csv(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
) -> Response:
    rows = (
        _filter_ledger_query(db, start_date, end_date)
        .order_by(FinancialLedgerEntry.created_at.asc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "created_at", "entry_type", "direction", "amount_inr", "rate_snapshot", "reference_type", "reference_id", "is_reversal", "notes"]
    )
    for r in rows:
        writer.writerow(
            [
                r.id,
                r.created_at.isoformat(),
                r.entry_type,
                r.direction,
                str(r.amount_inr),
                str(r.rate_snapshot) if r.rate_snapshot is not None else "",
                r.reference_type,
                r.reference_id,
                str(r.is_reversal),
                r.notes or "",
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=krishiconnect_reconciliation.csv"},
    )


@router.get("/financials/settings-history", response_model=List[SettingHistoryOut])
def list_financial_settings_history(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[SettingHistoryOut]:
    rows = (
        db.query(FinancialSettingHistory)
        .order_by(FinancialSettingHistory.changed_at.desc())
        .limit(limit)
        .all()
    )
    return [SettingHistoryOut.model_validate(r) for r in rows]


class OwnerBusinessSubscriptionOut(BaseModel):
    id: str
    user_id: str
    business_name: str
    business_email: Optional[str] = None
    plan_name: str
    billing_period: str
    price_inr: float
    status: str
    auto_renew: bool
    started_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    days_remaining: Optional[int] = None
    requires_review: bool
    review_reason: Optional[str] = None


@router.get("/business-subscriptions", response_model=List[OwnerBusinessSubscriptionOut])
def list_owner_business_subscriptions(
    status_filter: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> List[OwnerBusinessSubscriptionOut]:
    rows = (
        db.query(BusinessSubscription, User, BusinessProfile)
        .join(User, User.id == BusinessSubscription.user_id)
        .outerjoin(BusinessProfile, BusinessProfile.user_id == User.id)
        .order_by(BusinessSubscription.started_at.desc())
        .all()
    )
    now = datetime.now(timezone.utc)
    result: List[OwnerBusinessSubscriptionOut] = []
    for sub, user, profile in rows:
        meta = evaluate_subscription_status(sub, now=now)
        eff_status = meta["effective_status"]
        if status_filter and status_filter != "all":
            if status_filter == "requires_review" and not meta["requires_review"]:
                continue
            elif status_filter != "requires_review" and eff_status != status_filter:
                continue

        b_name = (profile.business_name if profile and profile.business_name else None) or user.full_name
        result.append(
            OwnerBusinessSubscriptionOut(
                id=sub.id,
                user_id=sub.user_id,
                business_name=b_name,
                business_email=user.email,
                plan_name=sub.plan_name,
                billing_period=meta["billing_period"],
                price_inr=float(sub.monthly_price_inr),
                status=eff_status,
                auto_renew=sub.auto_renew,
                started_at=sub.started_at,
                expires_at=sub.expires_at,
                cancelled_at=sub.cancelled_at,
                days_remaining=meta["days_remaining"],
                requires_review=meta["requires_review"],
                review_reason=meta["review_reason"],
            )
        )
    return result


class TrustSafetyFlagOut(BaseModel):
    flag_type: str
    severity: str
    target_type: str
    target_id: str
    summary: str
    requires_human_review: bool = True


@router.get("/trust-safety/flags", response_model=List[TrustSafetyFlagOut])
def list_trust_safety_flags(
    db: Session = Depends(get_db),
) -> List[TrustSafetyFlagOut]:
    """Detect suspicious listings, duplicate listing signals, high cancellations, and flagged reviews for human review."""
    flags: List[TrustSafetyFlagOut] = []

    # 1. Outlier pricing on active listings
    active_listings = db.query(FarmerListing).filter(FarmerListing.listing_status == ListingStatus.ACTIVE.value).all()
    seen_farmer_products: dict[tuple[str, str], int] = {}
    for l in active_listings:
        if l.asking_price < 2.0 or l.asking_price > 50000.0:
            flags.append(
                TrustSafetyFlagOut(
                    flag_type="suspicious_price",
                    severity="medium",
                    target_type="listing",
                    target_id=l.id,
                    summary=f"Listing '{l.product_name}' has unusual asking price ₹{l.asking_price}/{l.unit}.",
                )
            )
        key = (l.farmer_id, l.product_name.strip().lower())
        seen_farmer_products[key] = seen_farmer_products.get(key, 0) + 1
        if seen_farmer_products[key] == 2:
            flags.append(
                TrustSafetyFlagOut(
                    flag_type="duplicate_listing_signal",
                    severity="low",
                    target_type="listing",
                    target_id=l.id,
                    summary=f"Farmer {l.farmer_id} has multiple active listings for '{l.product_name}'.",
                )
            )

    # 2. High cancellation pattern per buyer (3+ cancelled orders)
    cancel_counts = (
        db.query(ParentOrder.buyer_id, func.count(ParentOrder.id))
        .filter(ParentOrder.status == ParentOrderStatus.CANCELLED.value)
        .group_by(ParentOrder.buyer_id)
        .all()
    )
    for buyer_id, cnt in cancel_counts:
        if cnt >= 3:
            flags.append(
                TrustSafetyFlagOut(
                    flag_type="high_cancellation_rate",
                    severity="medium",
                    target_type="user",
                    target_id=buyer_id,
                    summary=f"Buyer {buyer_id} has {cnt} cancelled orders; review before taking action.",
                )
            )

    # 3. Flagged reviews awaiting moderation
    flagged_reviews = db.query(Review).filter(Review.is_flagged.is_(True)).all()
    for rev in flagged_reviews:
        flags.append(
            TrustSafetyFlagOut(
                flag_type="flagged_review",
                severity="medium",
                target_type="review",
                target_id=rev.id,
                summary=f"Review {rev.id} (rating {rev.rating}/5) was reported and awaits Owner moderation.",
            )
        )

    return flags


class OwnerDeletionReviewRequest(BaseModel):
    decision: Literal["approved_anonymized", "retained_for_legal_hold", "rejected"]
    review_notes: Optional[str] = None


@router.get("/privacy/deletion-requests")
def list_deletion_requests_for_owner(db: Session = Depends(get_db)):
    rows = db.query(AccountDeletionRequest).order_by(AccountDeletionRequest.created_at.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "request_type": r.request_type,
            "reason": r.reason,
            "status": r.status,
            "retained_financial_records_count": r.retained_financial_records_count,
            "review_notes": r.review_notes,
            "created_at": r.created_at,
            "reviewed_at": r.reviewed_at,
        }
        for r in rows
    ]


@router.patch("/privacy/deletion-requests/{request_id}")
def review_deletion_request(
    request_id: str,
    payload: OwnerDeletionReviewRequest,
    owner: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
):
    req = db.get(AccountDeletionRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deletion request not found.")
    target_user = db.get(User, req.user_id)
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if target_user.role == UserRole.OWNER.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot anonymize an Owner account.")

    now = datetime.now(timezone.utc)
    req.status = payload.decision
    req.reviewed_by = owner.id
    req.review_notes = payload.review_notes
    req.reviewed_at = now

    # Anonymize non-financial personal contact fields while preserving orders & financial ledger records
    if payload.decision == "approved_anonymized":
        target_user.full_name = f"Deactivated User {target_user.id[:6]}"
        target_user.email = None
        target_user.phone = None
        target_user.district = None
        target_user.status = "suspended"
        db.add(target_user)

    db.add(req)
    db.add(
        AuditLog(
            actor_id=owner.id,
            action="owner.privacy_deletion_reviewed",
            target_type="account_deletion_request",
            target_id=req.id,
            details=json.dumps({"decision": payload.decision, "retained_records": req.retained_financial_records_count}),
        )
    )
    db.commit()
    db.refresh(req)
    return {
        "id": req.id,
        "status": req.status,
        "retained_financial_records_count": req.retained_financial_records_count,
        "reviewed_at": req.reviewed_at,
    }


class OwnerTestAlertRequest(BaseModel):
    severity: Literal["info", "warning", "critical"] = "warning"
    title: str = Field(..., min_length=3, max_length=120)
    message: str = Field(..., min_length=3, max_length=400)


@router.get("/operations/overview")
def get_owner_operations_overview(db: Session = Depends(get_db)):
    """Return service health, latency/error metrics, business anomalies, and integration status."""
    from sqlalchemy import text
    from app import main as app_main
    from app.services.monitoring import (
        collect_business_health_signals,
        get_integration_status,
        list_recent_alerts,
        list_recent_frontend_errors,
    )

    db_connected = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_connected = False

    metrics = getattr(app_main, "_metrics", {"total_requests": 0, "server_errors": 0, "total_duration_ms": 0.0})
    total_reqs = int(metrics.get("total_requests", 0))
    server_errors = int(metrics.get("server_errors", 0))
    avg_latency = round(float(metrics.get("total_duration_ms", 0.0)) / total_reqs, 2) if total_reqs > 0 else 0.0
    error_rate_pct = round((server_errors / total_reqs) * 100, 2) if total_reqs > 0 else 0.0

    return {
        "service_health": {
            "api_status": "healthy" if db_connected else "degraded",
            "database_status": "connected" if db_connected else "disconnected",
            "total_requests": total_reqs,
            "server_errors": server_errors,
            "error_rate_pct": error_rate_pct,
            "avg_latency_ms": avg_latency,
        },
        "business_signals": collect_business_health_signals(db),
        "integrations": get_integration_status(),
        "recent_client_errors": list_recent_frontend_errors(limit=15),
        "recent_alerts": list_recent_alerts(limit=15),
    }


@router.post("/operations/test-alert")
def trigger_owner_test_alert(
    payload: OwnerTestAlertRequest,
    owner: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
):
    """Dispatch a sanitized test alert through the configured alert provider."""
    from app.services.monitoring import get_alert_provider

    provider = get_alert_provider()
    result = provider.send_alert(payload.severity, payload.title, payload.message)
    db.add(
        AuditLog(
            actor_id=owner.id,
            action="owner.operations_test_alert",
            target_type="alert",
            target_id=result.id,
            details=json.dumps({"provider": result.provider, "severity": result.severity, "delivered": result.delivered}),
        )
    )
    db.commit()
    return result.__dict__
