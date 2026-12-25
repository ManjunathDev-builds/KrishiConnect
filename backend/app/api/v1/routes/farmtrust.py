import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.farmtrust import FarmTrustVerification
from app.models.finance import LedgerEntryType
from app.models.order import Notification
from app.models.product import FarmerListing, FarmTrustStatus
from app.models.user import User, UserRole
from app.schemas.farmtrust import (
    FarmTrustInspectRequest,
    FarmTrustRequestCreate,
    FarmTrustVerificationOut,
)
from app.services.finance import get_decimal_setting, record_ledger_entry
from app.services.notifications import dispatch_notification
from app.services.payments import get_payment_provider

router = APIRouter(prefix="/farmtrust", tags=["FarmTrust"])


@router.post("/requests", response_model=FarmTrustVerificationOut, status_code=status.HTTP_201_CREATED)
def request_lot_verification(
    payload: FarmTrustRequestCreate,
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> FarmTrustVerificationOut:
    listing = db.get(FarmerListing, payload.listing_id)
    if not listing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product listing not found.")
    if listing.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only request FarmTrust verification for your own product lots.",
        )

    existing_open = (
        db.query(FarmTrustVerification)
        .filter(
            FarmTrustVerification.listing_id == listing.id,
            FarmTrustVerification.status.in_(
                [
                    FarmTrustStatus.VERIFICATION_REQUESTED.value,
                    FarmTrustStatus.UNDER_INSPECTION.value,
                    FarmTrustStatus.VERIFIED.value,
                ]
            ),
        )
        .first()
    )
    if existing_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This product lot already has status '{existing_open.status}'.",
        )

    fee_paid = 0.0
    payment_ref = None
    if payload.verification_type == "lab_residue_test":
        fee = get_decimal_setting(db, "farmtrust_verification_fee_inr")
        if not payload.approve_fee:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Paid FarmTrust verification (₹{fee}) requires explicit fee approval.",
            )
        payment = get_payment_provider().create_sandbox_charge(
            db,
            user_id=current_user.id,
            amount=float(fee),
            purpose="farmtrust_verification",
        )
        fee_paid = float(fee)
        payment_ref = payment.provider_reference

    record = FarmTrustVerification(
        lot_code=f"FT-{uuid.uuid4().hex[:8].upper()}",
        listing_id=listing.id,
        farmer_id=current_user.id,
        status=FarmTrustStatus.VERIFICATION_REQUESTED.value,
        verification_type=payload.verification_type,
        fee_paid_inr=fee_paid,
        payment_reference=payment_ref,
        farmer_notes=payload.farmer_notes.strip() if payload.farmer_notes else None,
        photo_urls_json=json.dumps(payload.photo_urls),
    )
    listing.verification_status = FarmTrustStatus.VERIFICATION_REQUESTED.value
    db.add(record)
    db.add(listing)
    db.flush()
    if fee_paid > 0:
        record_ledger_entry(
            db,
            entry_type=LedgerEntryType.FARMTRUST_REVENUE.value,
            direction="credit",
            amount_inr=fee_paid,
            reference_type="farmtrust",
            reference_id=record.id,
            user_id=current_user.id,
            idempotency_key=f"farmtrust:{record.id}:fee",
            notes=f"FarmTrust {payload.verification_type} fee (approval still requires inspection)",
        )
    db.commit()
    db.refresh(record)
    return FarmTrustVerificationOut.model_validate(record)


@router.get("/my-requests", response_model=List[FarmTrustVerificationOut])
def list_my_verification_requests(
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> List[FarmTrustVerificationOut]:
    rows = (
        db.query(FarmTrustVerification)
        .filter(FarmTrustVerification.farmer_id == current_user.id)
        .order_by(FarmTrustVerification.created_at.desc())
        .all()
    )
    return [FarmTrustVerificationOut.model_validate(r) for r in rows]


@router.get("/records", response_model=List[FarmTrustVerificationOut])
def list_verification_records_for_owner(
    status_filter: Optional[str] = Query(default=None),
    _: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> List[FarmTrustVerificationOut]:
    query = db.query(FarmTrustVerification)
    if status_filter:
        query = query.filter(FarmTrustVerification.status == status_filter)
    rows = query.order_by(FarmTrustVerification.created_at.desc()).all()
    return [FarmTrustVerificationOut.model_validate(r) for r in rows]


@router.patch("/{verification_id}/inspect", response_model=FarmTrustVerificationOut)
def inspect_lot(
    verification_id: str,
    payload: FarmTrustInspectRequest,
    owner: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> FarmTrustVerificationOut:
    record = db.get(FarmTrustVerification, verification_id)
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification record not found.")

    now = datetime.now(timezone.utc)
    record.status = payload.status
    record.inspector_id = owner.id
    record.inspector_name = owner.full_name
    record.inspection_notes = payload.inspection_notes
    record.quality_score = payload.quality_score

    if payload.status == FarmTrustStatus.VERIFIED.value:
        record.verified_at = now
        record.expires_at = now + timedelta(days=payload.valid_days)

    listing = db.get(FarmerListing, record.listing_id)
    if listing:
        listing.verification_status = payload.status
        db.add(listing)

    db.add(
        AuditLog(
            actor_id=owner.id,
            action="farmtrust.lot_inspected",
            target_type="farmtrust_verification",
            target_id=record.id,
            details=json.dumps(
                {
                    "lot_code": record.lot_code,
                    "listing_id": record.listing_id,
                    "status": payload.status,
                    "quality_score": payload.quality_score,
                }
            ),
        )
    )
    dispatch_notification(
        db,
        user_id=record.farmer_id,
        title="FarmTrust Update",
        message=f"Lot {record.lot_code} status updated to '{payload.status}'.",
        category="farmtrust",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return FarmTrustVerificationOut.model_validate(record)


@router.get("/listings/{listing_id}", response_model=Optional[FarmTrustVerificationOut])
def get_listing_verification_record(listing_id: str, db: Session = Depends(get_db)):
    record = (
        db.query(FarmTrustVerification)
        .filter(FarmTrustVerification.listing_id == listing_id)
        .order_by(FarmTrustVerification.created_at.desc())
        .first()
    )
    if not record:
        return None
    return FarmTrustVerificationOut.model_validate(record)
