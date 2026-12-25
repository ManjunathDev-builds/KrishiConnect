import enum
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.user import new_uuid, utcnow


class ParentOrderStatus(str, enum.Enum):
    PLACED = "placed"
    PARTIALLY_ACCEPTED = "partially_accepted"
    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class SuborderStatus(str, enum.Enum):
    AWAITING_FARMER_ACCEPTANCE = "awaiting_farmer_acceptance"
    FARMER_ACCEPTED = "farmer_accepted"
    PREPARING_FOR_PICKUP = "preparing_for_pickup"
    PICKED_UP = "picked_up"
    AT_COLLECTION_CENTRE = "at_collection_centre"
    IN_TRANSIT = "in_transit"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class ParentOrder(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    order_number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    buyer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    buyer_role: Mapped[str] = mapped_column(String(20), nullable=False, default="consumer")
    delivery_address: Mapped[str] = mapped_column(String(300), nullable=False)
    urgency: Mapped[str] = mapped_column(String(20), nullable=False, default="standard")
    accept_split_delivery: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True, index=True)

    items_subtotal: Mapped[float] = mapped_column(Float, nullable=False)
    delivery_total: Mapped[float] = mapped_column(Float, nullable=False)
    coordination_fee: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tax_total: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    premium_discount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    grand_total: Mapped[float] = mapped_column(Float, nullable=False)
    refunded_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=ParentOrderStatus.PLACED.value, index=True
    )
    payment_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    suborders: Mapped[list["FarmerSuborder"]] = relationship(
        back_populates="parent_order", cascade="all, delete-orphan"
    )


class FarmerSuborder(Base):
    __tablename__ = "farmer_suborders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    suborder_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    parent_order_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    farmer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pickup_location: Mapped[str] = mapped_column(String(200), nullable=False)

    items_subtotal: Mapped[float] = mapped_column(Float, nullable=False)
    delivery_fee: Mapped[float] = mapped_column(Float, nullable=False)
    quoted_delivery_fee: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    delivery_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="direct")
    commission_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.03)
    commission_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    farmer_payable_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    refunded_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    suborder_total: Mapped[float] = mapped_column(Float, nullable=False)

    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default=SuborderStatus.AWAITING_FARMER_ACCEPTANCE.value, index=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    parent_order: Mapped["ParentOrder"] = relationship(back_populates="suborders")
    items: Mapped[list["OrderItem"]] = relationship(back_populates="suborder", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    suborder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("farmer_suborders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    listing_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("farmer_listings.id", ondelete="SET NULL"), nullable=True
    )
    product_name: Mapped[str] = mapped_column(String(150), nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False)
    quality_grade: Mapped[str] = mapped_column(String(30), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    line_total: Mapped[float] = mapped_column(Float, nullable=False)

    suborder: Mapped["FarmerSuborder"] = relationship(back_populates="items")

    __table_args__ = (CheckConstraint("quantity > 0", name="ck_order_item_qty_positive"),)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="orders")
    dedupe_key: Mapped[str | None] = mapped_column(String(140), unique=True, nullable=True, index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    delivery_status: Mapped[str] = mapped_column(String(20), nullable=False, default="sent")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
