import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.user import new_uuid, utcnow


class LedgerEntryType(str, enum.Enum):
    PRODUCT_GMV = "product_gmv"
    FARMER_COMMISSION = "farmer_commission"
    COMMISSION_REVERSAL = "commission_reversal"
    PLATFORM_SERVICE_FEE = "platform_service_fee"
    SUBSCRIPTION_REVENUE = "subscription_revenue"
    FARMTRUST_REVENUE = "farmtrust_revenue"
    DELIVERY_COLLECTION = "delivery_collection"
    LOGISTICS_PAYOUT = "logistics_payout"
    FARMER_PAYABLE = "farmer_payable"
    PAYMENT_PROCESSING_COST = "payment_processing_cost"
    REFUND = "refund"


class FinancialLedgerEntry(Base):
    __tablename__ = "financial_ledger_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    entry_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="credit")
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    rate_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)

    reference_type: Mapped[str] = mapped_column(String(30), nullable=False)
    reference_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    parent_order_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    suborder_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("farmer_suborders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    is_reversal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reversed_entry_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    __table_args__ = (Index("ix_ledger_type_created", "entry_type", "created_at"),)


class BusinessSubscription(Base):
    __tablename__ = "business_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    plan_name: Mapped[str] = mapped_column(String(80), nullable=False, default="B2B Pro Monthly")
    monthly_price_inr: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("499.00"))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active_sandbox", index=True)
    auto_renew: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FinancialSettingHistory(Base):
    __tablename__ = "financial_setting_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    setting_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str] = mapped_column(Text, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    changed_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
