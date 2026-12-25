import csv
import io
import json
from collections import defaultdict
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.audit import AuditLog, PlatformSetting
from app.models.farmtrust import FarmTrustVerification
from app.models.finance import FinancialLedgerEntry, FinancialSettingHistory, LedgerEntryType
from app.models.logistics import Delivery
from app.models.order import ParentOrder, ParentOrderStatus
from app.models.product import FarmerListing, FarmTrustStatus, ListingStatus, ProductCategory
from app.models.support import SupportTicket
from app.models.user import User, UserRole
from app.services.finance import DEFAULT_FINANCIAL_SETTINGS, q2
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
    if payload.resolution_notes is not None:
        ticket.resolution_notes = payload.resolution_notes
    db.add(ticket)
    db.add(
        AuditLog(
            actor_id=owner.id,
            action="owner.support_ticket_updated",
            target_type="support_ticket",
            target_id=ticket.id,
            details=json.dumps({"status": payload.status}),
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
