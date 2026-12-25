from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.product import FarmTrustStatus
from app.models.user import new_uuid, utcnow


class FarmTrustVerification(Base):
    __tablename__ = "farmtrust_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lot_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    listing_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("farmer_listings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    farmer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default=FarmTrustStatus.VERIFICATION_REQUESTED.value, index=True
    )
    farmer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_urls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    verification_type: Mapped[str] = mapped_column(String(40), nullable=False, default="standard_lot_check")
    fee_paid_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    payment_reference: Mapped[str | None] = mapped_column(String(80), nullable=True)

    inspector_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    inspector_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    inspection_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_score: Mapped[int | None] = mapped_column(Integer, nullable=True)

    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
