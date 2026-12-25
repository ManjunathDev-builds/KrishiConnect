import enum
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.user import new_uuid, utcnow


class QualityGrade(str, enum.Enum):
    GRADE_A = "grade_a"
    GRADE_B = "grade_b"
    ORGANIC = "organic"
    STANDARD = "standard"


class ListingStatus(str, enum.Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    SOLD_OUT = "sold_out"
    ARCHIVED = "archived"


class FarmTrustStatus(str, enum.Enum):
    NOT_VERIFIED = "not_verified"
    VERIFICATION_REQUESTED = "verification_requested"
    UNDER_INSPECTION = "under_inspection"
    VERIFIED = "verified"
    VERIFICATION_REJECTED = "verification_rejected"
    EXPIRED = "expired"


class ProductCategory(Base):
    __tablename__ = "product_categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name_en: Mapped[str] = mapped_column(String(80), nullable=False)
    name_kn: Mapped[str | None] = mapped_column(String(120), nullable=True)
    name_hi: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class FarmerListing(Base):
    __tablename__ = "farmer_listings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    farmer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_urls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    available_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    reserved_quantity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    unit: Mapped[str] = mapped_column(String(30), nullable=False)
    asking_price: Mapped[float] = mapped_column(Float, nullable=False)
    quality_grade: Mapped[str] = mapped_column(String(30), nullable=False, default=QualityGrade.STANDARD.value)

    harvest_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    availability_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    farm_location: Mapped[str] = mapped_column(String(200), nullable=False)
    pickup_location: Mapped[str] = mapped_column(String(200), nullable=False)

    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default=FarmTrustStatus.NOT_VERIFIED.value
    )
    listing_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default=ListingStatus.ACTIVE.value, index=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    category: Mapped["ProductCategory"] = relationship()

    __table_args__ = (
        CheckConstraint("available_quantity >= 0", name="ck_listing_available_qty_non_negative"),
        CheckConstraint("reserved_quantity >= 0", name="ck_listing_reserved_qty_non_negative"),
        CheckConstraint("asking_price > 0", name="ck_listing_price_positive"),
        Index("ix_farmer_listings_status_category", "listing_status", "category_id"),
    )


class ProductImage(Base):
    __tablename__ = "product_images"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    filename: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    uploader_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
