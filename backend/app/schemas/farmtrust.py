from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


InspectionStatusLiteral = Literal[
    "under_inspection",
    "correction_requested",
    "verified",
    "verification_rejected",
    "expired",
]
VerificationTypeLiteral = Literal["standard_lot_check", "lab_residue_test"]


class FarmTrustRequestCreate(BaseModel):
    listing_id: str
    verification_type: VerificationTypeLiteral = "standard_lot_check"
    approve_fee: bool = False
    farmer_notes: Optional[str] = Field(default=None, max_length=1000)
    photo_urls: List[str] = Field(default_factory=list, max_length=6)


class FarmTrustInspectRequest(BaseModel):
    status: InspectionStatusLiteral
    inspection_notes: Optional[str] = Field(default=None, max_length=1000)
    quality_score: Optional[int] = Field(default=None, ge=1, le=100)
    valid_days: int = Field(default=30, ge=1, le=365)


class FarmTrustVerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    lot_code: str
    listing_id: str
    farmer_id: str
    status: str
    verification_type: str = "standard_lot_check"
    fee_paid_inr: float = 0.0
    payment_reference: Optional[str] = None
    farmer_notes: Optional[str] = None
    inspector_name: Optional[str] = None
    inspection_notes: Optional[str] = None
    quality_score: Optional[int] = None
    verified_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    created_at: datetime
