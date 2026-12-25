from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.user import new_uuid, utcnow


class MatchResult(Base):
    __tablename__ = "match_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    demand_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("demand_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode: Mapped[str] = mapped_column(String(30), nullable=False)
    total_matched_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_items_cost: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_delivery_cost: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_total_cost: Mapped[float] = mapped_column(Float, nullable=False)
    allocations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
