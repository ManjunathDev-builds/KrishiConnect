import enum
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.user import new_uuid, utcnow


class DeliveryMode(str, enum.Enum):
    DIRECT = "direct"
    COLLECTION_CENTRE = "collection_centre"
    CONSOLIDATED = "consolidated"
    REGIONAL_HUB = "regional_hub"
    BULK = "bulk"


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    partner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vehicle_type: Mapped[str] = mapped_column(String(40), nullable=False)
    registration_number: Mapped[str] = mapped_column(String(30), nullable=False)
    capacity_kg: Mapped[float] = mapped_column(Float, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (CheckConstraint("capacity_kg > 0", name="ck_vehicle_capacity_positive"),)


class CollectionCentre(Base):
    __tablename__ = "collection_centres"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    village_or_town: Mapped[str] = mapped_column(String(120), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(100), nullable=False, default="Karnataka")
    storage_capacity_kg: Mapped[float] = mapped_column(Float, nullable=False, default=5000.0)
    supported_categories: Mapped[str] = mapped_column(String(255), nullable=False, default="all")
    operating_status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    is_regional_hub: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Delivery(Base):
    __tablename__ = "deliveries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    suborder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("farmer_suborders.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    partner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vehicle_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vehicles.id", ondelete="SET NULL"), nullable=True
    )
    collection_centre_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("collection_centres.id", ondelete="SET NULL"), nullable=True
    )
    delivery_mode: Mapped[str] = mapped_column(String(30), nullable=False, default=DeliveryMode.DIRECT.value)
    pickup_location: Mapped[str] = mapped_column(String(200), nullable=False)
    dropoff_location: Mapped[str] = mapped_column(String(300), nullable=False)
    estimated_distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_cost: Mapped[float] = mapped_column(Float, nullable=False)
    partner_earnings: Mapped[float] = mapped_column(Float, nullable=False)
    stage: Mapped[str] = mapped_column(String(40), nullable=False, default="assigned", index=True)
    pickup_proof_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivery_proof_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
