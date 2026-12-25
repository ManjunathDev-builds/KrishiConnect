import enum
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.product import FarmerListing, ProductCategory
from app.models.user import new_uuid, utcnow


class DeliveryUrgency(str, enum.Enum):
    STANDARD = "standard"
    EXPRESS = "express"
    FLEXIBLE = "flexible"


class DemandStatus(str, enum.Enum):
    OPEN = "open"
    MATCHED = "matched"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class DemandRequest(Base):
    __tablename__ = "demand_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    requester_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    requester_role: Mapped[str] = mapped_column(String(20), nullable=False, default="consumer")
    category_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("product_categories.id", ondelete="SET NULL"), nullable=True
    )
    product_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    required_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(30), nullable=False, default="kg")
    quality_grade: Mapped[str | None] = mapped_column(String(30), nullable=True)
    max_budget: Mapped[float | None] = mapped_column(Float, nullable=True)
    delivery_location: Mapped[str] = mapped_column(String(200), nullable=False)
    required_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    urgency: Mapped[str] = mapped_column(String(20), nullable=False, default=DeliveryUrgency.STANDARD.value)
    preferred_farmer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=DemandStatus.OPEN.value, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    category: Mapped["ProductCategory | None"] = relationship()

    __table_args__ = (
        CheckConstraint("required_quantity > 0", name="ck_demand_qty_positive"),
        CheckConstraint("max_budget IS NULL OR max_budget > 0", name="ck_demand_budget_positive"),
    )


class CartItem(Base):
    __tablename__ = "cart_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    consumer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    listing_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("farmer_listings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    listing: Mapped["FarmerListing"] = relationship()

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_cart_qty_positive"),
        UniqueConstraint("consumer_id", "listing_id", name="uq_cart_consumer_listing"),
    )
