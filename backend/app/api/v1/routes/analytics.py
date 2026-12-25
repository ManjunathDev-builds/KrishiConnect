import csv
import io
from collections import defaultdict
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.finance import BusinessSubscription
from app.models.logistics import Delivery
from app.models.order import (
    FarmerSuborder,
    OrderItem,
    ParentOrder,
    ParentOrderStatus,
    SuborderStatus,
)
from app.models.product import FarmerListing, ListingStatus
from app.models.revenue import Review
from app.models.user import User, UserRole
from app.services.finance import q2

router = APIRouter(prefix="/analytics", tags=["Role Analytics & Reporting"])


def _apply_date_bounds(query, column, start_date: Optional[date], end_date: Optional[date]):
    if start_date:
        query = query.filter(column >= datetime.combine(start_date, time.min, tzinfo=timezone.utc))
    if end_date:
        query = query.filter(column <= datetime.combine(end_date, time.max, tzinfo=timezone.utc))
    return query


class ProductSalesItem(BaseModel):
    listing_id: Optional[str] = None
    product_name: str
    quantity_sold: float
    gross_revenue_inr: float
    orders_count: int


class FarmerAnalyticsOut(BaseModel):
    total_listings: int
    active_listings: int
    total_orders: int
    completed_orders: int
    cancelled_or_rejected_orders: int
    gross_sales_inr: float
    commission_deducted_inr: float
    net_earnings_inr: float
    refunded_inr: float
    average_rating: Optional[float] = None
    review_count: int
    product_sales: List[ProductSalesItem]


@router.get("/farmer", response_model=FarmerAnalyticsOut)
def get_farmer_analytics(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> FarmerAnalyticsOut:
    listings = db.query(FarmerListing).filter(FarmerListing.farmer_id == current_user.id).all()
    active_listings = sum(1 for l in listings if l.listing_status == ListingStatus.ACTIVE.value)

    sub_q = db.query(FarmerSuborder).filter(FarmerSuborder.farmer_id == current_user.id)
    sub_q = _apply_date_bounds(sub_q, FarmerSuborder.created_at, start_date, end_date)
    suborders = sub_q.all()

    completed_subs = [s for s in suborders if s.status == SuborderStatus.DELIVERED.value]
    cancelled_subs = [
        s for s in suborders if s.status in (SuborderStatus.CANCELLED.value, SuborderStatus.REJECTED.value)
    ]

    gross_sales = q2(sum(Decimal(str(s.items_subtotal)) for s in completed_subs))
    comm_total = q2(sum(Decimal(str(s.commission_amount)) for s in completed_subs))
    net_total = q2(sum(Decimal(str(s.farmer_payable_amount)) for s in completed_subs))
    refunded = q2(sum(Decimal(str(s.refunded_amount)) for s in suborders))

    # Product-wise sales across completed suborders
    completed_ids = [s.id for s in completed_subs]
    product_map: dict[tuple[Optional[str], str], dict] = {}
    if completed_ids:
        items = db.query(OrderItem).filter(OrderItem.suborder_id.in_(completed_ids)).all()
        for it in items:
            key = (it.listing_id, it.product_name)
            entry = product_map.setdefault(
                key,
                {
                    "listing_id": it.listing_id,
                    "product_name": it.product_name,
                    "quantity_sold": 0.0,
                    "gross_revenue_inr": Decimal("0.00"),
                    "suborders": set(),
                },
            )
            entry["quantity_sold"] += it.quantity
            entry["gross_revenue_inr"] += q2(it.line_total)
            entry["suborders"].add(it.suborder_id)

    product_sales = [
        ProductSalesItem(
            listing_id=v["listing_id"],
            product_name=v["product_name"],
            quantity_sold=round(v["quantity_sold"], 2),
            gross_revenue_inr=float(q2(v["gross_revenue_inr"])),
            orders_count=len(v["suborders"]),
        )
        for v in sorted(product_map.values(), key=lambda x: x["gross_revenue_inr"], reverse=True)
    ]

    avg_rating, rev_count = (
        db.query(func.avg(Review.rating), func.count(Review.id))
        .filter(Review.target_user_id == current_user.id, Review.is_flagged.is_(False))
        .first()
    )

    return FarmerAnalyticsOut(
        total_listings=len(listings),
        active_listings=active_listings,
        total_orders=len(suborders),
        completed_orders=len(completed_subs),
        cancelled_or_rejected_orders=len(cancelled_subs),
        gross_sales_inr=float(gross_sales),
        commission_deducted_inr=float(comm_total),
        net_earnings_inr=float(net_total),
        refunded_inr=float(refunded),
        average_rating=round(float(avg_rating), 2) if avg_rating is not None else None,
        review_count=int(rev_count or 0),
        product_sales=product_sales,
    )


@router.get("/farmer/export")
def export_farmer_sales_csv(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> Response:
    sub_q = db.query(FarmerSuborder).filter(FarmerSuborder.farmer_id == current_user.id)
    sub_q = _apply_date_bounds(sub_q, FarmerSuborder.created_at, start_date, end_date)
    rows = sub_q.order_by(FarmerSuborder.created_at.asc()).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["suborder_number", "created_at", "status", "items_subtotal_inr", "commission_rate", "commission_inr", "net_payable_inr", "refunded_inr"]
    )
    for r in rows:
        writer.writerow(
            [
                r.suborder_number,
                r.created_at.isoformat(),
                r.status,
                r.items_subtotal,
                r.commission_rate,
                r.commission_amount,
                r.farmer_payable_amount,
                r.refunded_amount,
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=farmer_sales_report.csv"},
    )


class TopFarmerStat(BaseModel):
    farmer_id: str
    farmer_name: str
    orders_count: int
    total_spent_inr: float


class TopProductStat(BaseModel):
    product_name: str
    quantity_bought: float
    total_spent_inr: float


class ConsumerAnalyticsOut(BaseModel):
    total_orders: int
    completed_orders: int
    cancelled_orders: int
    total_spent_inr: float
    delivery_spent_inr: float
    premium_savings_inr: float
    refunded_inr: float
    top_farmers: List[TopFarmerStat]
    top_products: List[TopProductStat]


@router.get("/consumer", response_model=ConsumerAnalyticsOut)
def get_consumer_analytics(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value)),
    db: Session = Depends(get_db),
) -> ConsumerAnalyticsOut:
    ord_q = db.query(ParentOrder).filter(ParentOrder.buyer_id == current_user.id)
    ord_q = _apply_date_bounds(ord_q, ParentOrder.created_at, start_date, end_date)
    orders = ord_q.all()

    non_cancelled = [o for o in orders if o.status != ParentOrderStatus.CANCELLED.value]
    completed = [o for o in orders if o.status == ParentOrderStatus.COMPLETED.value]
    cancelled = [o for o in orders if o.status == ParentOrderStatus.CANCELLED.value]

    total_spent = q2(sum(Decimal(str(o.grand_total)) for o in non_cancelled))
    deliv_spent = q2(sum(Decimal(str(o.delivery_total)) for o in non_cancelled))
    savings = q2(sum(Decimal(str(o.premium_discount)) for o in non_cancelled))
    refunded = q2(sum(Decimal(str(o.refunded_amount)) for o in orders))

    order_ids = [o.id for o in non_cancelled]
    farmer_stats: dict[str, dict] = {}
    prod_stats: dict[str, dict] = {}
    if order_ids:
        subs = (
            db.query(FarmerSuborder, User.full_name)
            .join(User, User.id == FarmerSuborder.farmer_id)
            .filter(FarmerSuborder.parent_order_id.in_(order_ids))
            .all()
        )
        sub_ids = []
        for sub, fname in subs:
            sub_ids.append(sub.id)
            fs = farmer_stats.setdefault(
                sub.farmer_id,
                {"farmer_id": sub.farmer_id, "farmer_name": fname, "orders_count": 0, "total_spent_inr": Decimal("0.00")},
            )
            fs["orders_count"] += 1
            fs["total_spent_inr"] += q2(sub.suborder_total)

        if sub_ids:
            for it in db.query(OrderItem).filter(OrderItem.suborder_id.in_(sub_ids)).all():
                ps = prod_stats.setdefault(
                    it.product_name,
                    {"product_name": it.product_name, "quantity_bought": 0.0, "total_spent_inr": Decimal("0.00")},
                )
                ps["quantity_bought"] += it.quantity
                ps["total_spent_inr"] += q2(it.line_total)

    return ConsumerAnalyticsOut(
        total_orders=len(orders),
        completed_orders=len(completed),
        cancelled_orders=len(cancelled),
        total_spent_inr=float(total_spent),
        delivery_spent_inr=float(deliv_spent),
        premium_savings_inr=float(savings),
        refunded_inr=float(refunded),
        top_farmers=[
            TopFarmerStat(
                farmer_id=v["farmer_id"],
                farmer_name=v["farmer_name"],
                orders_count=v["orders_count"],
                total_spent_inr=float(q2(v["total_spent_inr"])),
            )
            for v in sorted(farmer_stats.values(), key=lambda x: x["total_spent_inr"], reverse=True)[:5]
        ],
        top_products=[
            TopProductStat(
                product_name=v["product_name"],
                quantity_bought=round(v["quantity_bought"], 2),
                total_spent_inr=float(q2(v["total_spent_inr"])),
            )
            for v in sorted(prod_stats.values(), key=lambda x: x["total_spent_inr"], reverse=True)[:5]
        ],
    )


class SupplierPerformanceItem(BaseModel):
    farmer_id: str
    farmer_name: str
    suborders_count: int
    delivered_count: int
    rejected_count: int
    total_spend_inr: float


class BusinessAnalyticsOut(BaseModel):
    total_orders: int
    completed_orders: int
    total_procurement_spend_inr: float
    delivery_spend_inr: float
    subscription_status: Optional[str] = None
    subscription_expires_at: Optional[datetime] = None
    supplier_performance: List[SupplierPerformanceItem]


@router.get("/business", response_model=BusinessAnalyticsOut)
def get_business_analytics(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> BusinessAnalyticsOut:
    ord_q = db.query(ParentOrder).filter(ParentOrder.buyer_id == current_user.id)
    ord_q = _apply_date_bounds(ord_q, ParentOrder.created_at, start_date, end_date)
    orders = ord_q.all()
    non_cancelled = [o for o in orders if o.status != ParentOrderStatus.CANCELLED.value]
    completed = [o for o in orders if o.status == ParentOrderStatus.COMPLETED.value]

    sub_row = (
        db.query(BusinessSubscription)
        .filter(BusinessSubscription.user_id == current_user.id)
        .order_by(BusinessSubscription.started_at.desc())
        .first()
    )

    sup_map: dict[str, dict] = {}
    order_ids = [o.id for o in non_cancelled]
    if order_ids:
        subs = (
            db.query(FarmerSuborder, User.full_name)
            .join(User, User.id == FarmerSuborder.farmer_id)
            .filter(FarmerSuborder.parent_order_id.in_(order_ids))
            .all()
        )
        for s, fname in subs:
            entry = sup_map.setdefault(
                s.farmer_id,
                {
                    "farmer_id": s.farmer_id,
                    "farmer_name": fname,
                    "suborders_count": 0,
                    "delivered_count": 0,
                    "rejected_count": 0,
                    "total_spend_inr": Decimal("0.00"),
                },
            )
            entry["suborders_count"] += 1
            if s.status == SuborderStatus.DELIVERED.value:
                entry["delivered_count"] += 1
            elif s.status == SuborderStatus.REJECTED.value:
                entry["rejected_count"] += 1
            entry["total_spend_inr"] += q2(s.suborder_total)

    return BusinessAnalyticsOut(
        total_orders=len(orders),
        completed_orders=len(completed),
        total_procurement_spend_inr=float(q2(sum(Decimal(str(o.grand_total)) for o in non_cancelled))),
        delivery_spend_inr=float(q2(sum(Decimal(str(o.delivery_total)) for o in non_cancelled))),
        subscription_status=sub_row.status if sub_row else None,
        subscription_expires_at=sub_row.expires_at if sub_row else None,
        supplier_performance=[
            SupplierPerformanceItem(
                farmer_id=v["farmer_id"],
                farmer_name=v["farmer_name"],
                suborders_count=v["suborders_count"],
                delivered_count=v["delivered_count"],
                rejected_count=v["rejected_count"],
                total_spend_inr=float(q2(v["total_spend_inr"])),
            )
            for v in sorted(sup_map.values(), key=lambda x: x["total_spend_inr"], reverse=True)
        ],
    )


class LogisticsAnalyticsOut(BaseModel):
    total_assigned: int
    completed_deliveries: int
    failed_deliveries: int
    active_deliveries: int
    completion_rate_pct: float
    total_earnings_inr: float
    total_distance_km: float


@router.get("/logistics", response_model=LogisticsAnalyticsOut)
def get_logistics_analytics(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.LOGISTICS.value)),
    db: Session = Depends(get_db),
) -> LogisticsAnalyticsOut:
    del_q = db.query(Delivery).filter(Delivery.partner_id == current_user.id)
    del_q = _apply_date_bounds(del_q, Delivery.created_at, start_date, end_date)
    rows = del_q.all()

    completed = [d for d in rows if d.stage == "delivered"]
    failed = [d for d in rows if d.stage == "failed"]
    active = [d for d in rows if d.stage not in ("delivered", "failed")]
    finished = len(completed) + len(failed)
    rate = round((len(completed) / finished) * 100, 1) if finished > 0 else 0.0

    return LogisticsAnalyticsOut(
        total_assigned=len(rows),
        completed_deliveries=len(completed),
        failed_deliveries=len(failed),
        active_deliveries=len(active),
        completion_rate_pct=rate,
        total_earnings_inr=float(q2(sum(Decimal(str(d.partner_earnings)) for d in completed))),
        total_distance_km=round(sum(d.estimated_distance_km for d in completed), 1),
    )
