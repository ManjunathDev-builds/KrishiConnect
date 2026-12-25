"""Accurate Decimal-based Commission & Immutable Financial Ledger Engine."""
import calendar
import math
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from sqlalchemy.orm import Session

from app.models.audit import PlatformSetting
from app.models.finance import BusinessSubscription, FinancialLedgerEntry, LedgerEntryType
from app.models.order import FarmerSuborder, ParentOrder


TWO_PLACES = Decimal("0.01")

DEFAULT_FINANCIAL_SETTINGS = {
    "farmer_commission_rate": "0.03",
    "business_subscription_monthly_inr": "499.00",
    "logistics_coordination_fee_inr": "0.00",
    "farmtrust_verification_fee_inr": "199.00",
    "delivery_base_fee_inr": "25.00",
    "delivery_per_km_inr": "1.40",
    "delivery_weight_surcharge_per_kg_inr": "0.40",
    "shared_delivery_discount_factor": "0.70",
    "payment_processing_fee_pct": "0.02",
}


def q2(value: Decimal | float | int | str) -> Decimal:
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def get_decimal_setting(db: Session, key: str) -> Decimal:
    default = DEFAULT_FINANCIAL_SETTINGS.get(key, "0.00")
    row = db.get(PlatformSetting, key)
    if row:
        try:
            return Decimal(row.value)
        except Exception:
            return Decimal(default)
    return Decimal(default)


def compute_commission(eligible_product_subtotal: Decimal | float, rate: Decimal | float) -> tuple[Decimal, Decimal]:
    """Calculate (commission, net_farmer_payable) on eligible product subtotal only.

    Excludes delivery charges and separately displayed taxes.
    """
    subtotal_d = q2(eligible_product_subtotal)
    rate_d = Decimal(str(rate))
    commission = (subtotal_d * rate_d).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    net_payable = (subtotal_d - commission).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return commission, net_payable


def record_ledger_entry(
    db: Session,
    *,
    entry_type: str,
    direction: str,
    amount_inr: Decimal | float,
    reference_type: str,
    reference_id: str,
    idempotency_key: str,
    rate_snapshot: Optional[Decimal | float] = None,
    parent_order_id: Optional[str] = None,
    suborder_id: Optional[str] = None,
    user_id: Optional[str] = None,
    is_reversal: bool = False,
    reversed_entry_id: Optional[str] = None,
    notes: Optional[str] = None,
) -> FinancialLedgerEntry:
    for obj in db.new:
        if isinstance(obj, FinancialLedgerEntry) and obj.idempotency_key == idempotency_key:
            return obj

    existing = (
        db.query(FinancialLedgerEntry)
        .filter(FinancialLedgerEntry.idempotency_key == idempotency_key)
        .first()
    )
    if existing:
        return existing

    entry = FinancialLedgerEntry(
        entry_type=entry_type,
        direction=direction,
        amount_inr=q2(amount_inr),
        rate_snapshot=Decimal(str(rate_snapshot)) if rate_snapshot is not None else None,
        reference_type=reference_type,
        reference_id=reference_id,
        parent_order_id=parent_order_id,
        suborder_id=suborder_id,
        user_id=user_id,
        idempotency_key=idempotency_key,
        is_reversal=is_reversal,
        reversed_entry_id=reversed_entry_id,
        notes=notes,
    )
    db.add(entry)
    db.flush()
    return entry


def settle_suborder_completion(db: Session, parent_order: ParentOrder, suborder: FarmerSuborder) -> None:
    """Calculate 3% commission & record immutable ledger entries when a suborder is delivered/completed."""
    rate = Decimal(str(suborder.commission_rate))
    product_sub = q2(suborder.items_subtotal)
    commission, net_payable = compute_commission(product_sub, rate)

    suborder.commission_amount = float(commission)
    suborder.farmer_payable_amount = float(net_payable)
    db.add(suborder)

    # 1. Product GMV
    record_ledger_entry(
        db,
        entry_type=LedgerEntryType.PRODUCT_GMV.value,
        direction="memo",
        amount_inr=product_sub,
        reference_type="suborder",
        reference_id=suborder.id,
        parent_order_id=parent_order.id,
        suborder_id=suborder.id,
        user_id=suborder.farmer_id,
        idempotency_key=f"suborder:{suborder.id}:gmv",
        notes=f"Product GMV for {suborder.suborder_number}",
    )
    # 2. Farmer Commission (Platform Revenue)
    record_ledger_entry(
        db,
        entry_type=LedgerEntryType.FARMER_COMMISSION.value,
        direction="credit",
        amount_inr=commission,
        rate_snapshot=rate,
        reference_type="suborder",
        reference_id=suborder.id,
        parent_order_id=parent_order.id,
        suborder_id=suborder.id,
        user_id=suborder.farmer_id,
        idempotency_key=f"suborder:{suborder.id}:commission",
        notes=f"Commission ({rate * 100}%) on product subtotal ₹{product_sub}",
    )
    # 3. Farmer Net Payable
    record_ledger_entry(
        db,
        entry_type=LedgerEntryType.FARMER_PAYABLE.value,
        direction="debit",
        amount_inr=net_payable,
        reference_type="suborder",
        reference_id=suborder.id,
        parent_order_id=parent_order.id,
        suborder_id=suborder.id,
        user_id=suborder.farmer_id,
        idempotency_key=f"suborder:{suborder.id}:farmer_payable",
        notes=f"Net payable to farmer after commission",
    )

    # 4. Delivery Collection & Logistics Payout (separated from Platform Revenue)
    delivery_fee = q2(suborder.delivery_fee)
    if delivery_fee > Decimal("0.00"):
        logistics_payout = (delivery_fee * Decimal("0.85")).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        record_ledger_entry(
            db,
            entry_type=LedgerEntryType.DELIVERY_COLLECTION.value,
            direction="credit",
            amount_inr=delivery_fee,
            reference_type="suborder",
            reference_id=suborder.id,
            parent_order_id=parent_order.id,
            suborder_id=suborder.id,
            idempotency_key=f"suborder:{suborder.id}:delivery_collection",
        )
        record_ledger_entry(
            db,
            entry_type=LedgerEntryType.LOGISTICS_PAYOUT.value,
            direction="debit",
            amount_inr=logistics_payout,
            reference_type="suborder",
            reference_id=suborder.id,
            parent_order_id=parent_order.id,
            suborder_id=suborder.id,
            idempotency_key=f"suborder:{suborder.id}:logistics_payout",
        )

    # 5. Payment Processing Cost (variable cost)
    proc_pct = get_decimal_setting(db, "payment_processing_fee_pct")
    proc_cost = (q2(suborder.suborder_total) * proc_pct).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    if proc_cost > Decimal("0.00"):
        record_ledger_entry(
            db,
            entry_type=LedgerEntryType.PAYMENT_PROCESSING_COST.value,
            direction="debit",
            amount_inr=proc_cost,
            rate_snapshot=proc_pct,
            reference_type="suborder",
            reference_id=suborder.id,
            parent_order_id=parent_order.id,
            suborder_id=suborder.id,
            idempotency_key=f"suborder:{suborder.id}:proc_cost",
        )

    # 6. Optional Logistics Coordination Fee on Parent Order (idempotent per order)
    coord_fee = q2(parent_order.coordination_fee)
    if coord_fee > Decimal("0.00"):
        record_ledger_entry(
            db,
            entry_type=LedgerEntryType.PLATFORM_SERVICE_FEE.value,
            direction="credit",
            amount_inr=coord_fee,
            reference_type="order",
            reference_id=parent_order.id,
            parent_order_id=parent_order.id,
            user_id=parent_order.buyer_id,
            idempotency_key=f"order:{parent_order.id}:coordination_fee",
            notes=f"Logistics coordination fee for {parent_order.order_number}",
        )


def record_suborder_refund(
    db: Session,
    *,
    parent_order: ParentOrder,
    suborder: FarmerSuborder,
    refund_product_amount: Decimal,
    refund_delivery_amount: Decimal = Decimal("0.00"),
    refund_ref: str,
    reason: Optional[str] = None,
) -> tuple[Decimal, Decimal]:
    """Record partial or full refund and reverse proportional farmer commission via immutable entries."""
    prod_ref = q2(refund_product_amount)
    del_ref = q2(refund_delivery_amount)
    total_ref = (prod_ref + del_ref).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    rate = Decimal(str(suborder.commission_rate))
    comm_reversal = (prod_ref * rate).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    record_ledger_entry(
        db,
        entry_type=LedgerEntryType.REFUND.value,
        direction="debit",
        amount_inr=total_ref,
        reference_type="suborder",
        reference_id=suborder.id,
        parent_order_id=parent_order.id,
        suborder_id=suborder.id,
        user_id=parent_order.buyer_id,
        idempotency_key=f"refund:{suborder.id}:{refund_ref}",
        is_reversal=True,
        notes=reason or f"Refund for {suborder.suborder_number}",
    )

    if comm_reversal > Decimal("0.00") and suborder.commission_amount > 0:
        original_comm = db.query(FinancialLedgerEntry).filter(
            FinancialLedgerEntry.idempotency_key == f"suborder:{suborder.id}:commission"
        ).first()
        record_ledger_entry(
            db,
            entry_type=LedgerEntryType.COMMISSION_REVERSAL.value,
            direction="debit",
            amount_inr=comm_reversal,
            rate_snapshot=rate,
            reference_type="suborder",
            reference_id=suborder.id,
            parent_order_id=parent_order.id,
            suborder_id=suborder.id,
            user_id=suborder.farmer_id,
            idempotency_key=f"comm_rev:{suborder.id}:{refund_ref}",
            is_reversal=True,
            reversed_entry_id=original_comm.id if original_comm else None,
            notes=f"Commission reversal on ₹{prod_ref} product refund",
        )
        suborder.commission_amount = float(max(Decimal("0.00"), q2(suborder.commission_amount) - comm_reversal))
        suborder.farmer_payable_amount = float(
            max(Decimal("0.00"), q2(suborder.farmer_payable_amount) - (prod_ref - comm_reversal))
        )

    suborder.refunded_amount = float(q2(suborder.refunded_amount) + total_ref)
    parent_order.refunded_amount = float(q2(parent_order.refunded_amount) + total_ref)
    db.add(suborder)
    db.add(parent_order)
    return total_ref, comm_reversal


def calculate_subscription_expiry(started_at: datetime, billing_period: str = "monthly") -> datetime:
    """Compute exact calendar-month or calendar-year expiry from activation timestamp."""
    if billing_period == "annual":
        target_year = started_at.year + 1
        target_month = started_at.month
    else:
        total_months = started_at.month  # 1-indexed; +1 month => index = month
        target_year = started_at.year + (total_months // 12)
        target_month = (total_months % 12) + 1

    max_day = calendar.monthrange(target_year, target_month)[1]
    return started_at.replace(year=target_year, month=target_month, day=min(started_at.day, max_day))


def evaluate_subscription_status(
    sub: BusinessSubscription, now: Optional[datetime] = None
) -> dict:
    """Evaluate subscription status, days remaining, and missing-date review flag without inventing dates."""
    ref_now = now or datetime.now(timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=timezone.utc)

    plan_lower = (sub.plan_name or "").lower()
    billing_period = "annual" if ("annual" in plan_lower or "year" in plan_lower) else "monthly"

    if sub.started_at is None or sub.expires_at is None:
        return {
            "effective_status": sub.status,
            "billing_period": billing_period,
            "days_remaining": None,
            "requires_review": True,
            "review_reason": "Missing start or expiry date; manual review required.",
        }

    exp = sub.expires_at if sub.expires_at.tzinfo else sub.expires_at.replace(tzinfo=timezone.utc)
    if sub.status == "cancelled":
        return {
            "effective_status": "cancelled",
            "billing_period": billing_period,
            "days_remaining": 0,
            "requires_review": False,
            "review_reason": None,
        }

    if sub.status == "pending":
        return {
            "effective_status": "pending",
            "billing_period": billing_period,
            "days_remaining": None,
            "requires_review": False,
            "review_reason": None,
        }

    if exp <= ref_now:
        return {
            "effective_status": "expired",
            "billing_period": billing_period,
            "days_remaining": 0,
            "requires_review": False,
            "review_reason": None,
        }

    days_rem = max(0, math.ceil((exp - ref_now).total_seconds() / 86400))
    return {
        "effective_status": sub.status,
        "billing_period": billing_period,
        "days_remaining": days_rem,
        "requires_review": False,
        "review_reason": None,
    }

    suborder.refunded_amount = float(q2(suborder.refunded_amount) + total_ref)
    parent_order.refunded_amount = float(q2(parent_order.refunded_amount) + total_ref)
    db.add(suborder)
    db.add(parent_order)
    return total_ref, comm_reversal
