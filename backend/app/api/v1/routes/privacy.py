from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.finance import FinancialLedgerEntry
from app.models.order import ParentOrder
from app.models.privacy import AccountDeletionRequest, UserConsent
from app.models.revenue import Review
from app.models.support import NotificationPreference, SupportTicket
from app.models.user import User

router = APIRouter(prefix="/privacy", tags=["Data Privacy & Governance"])

DRAFT_POLICY_VERSIONS = {
    "privacy_policy": "2026-12-v1-draft",
    "terms_of_service": "2026-12-v1-draft",
    "optional_communications": "2026-12-v1-draft",
}

RETENTION_SCHEDULE = [
    {"category": "Financial Ledger & Tax Records", "retention": "8 years (statutory financial/audit retention)", "auto_delete": False},
    {"category": "Orders & Suborders", "retention": "8 years (transaction & dispute traceability)", "auto_delete": False},
    {"category": "Audit & Security Logs", "retention": "5 years", "auto_delete": False},
    {"category": "Account Profile & Contact Info", "retention": "Active account lifetime; anonymized on approved deletion", "auto_delete": False},
    {"category": "Notifications & Support Tickets", "retention": "3 years after resolution", "auto_delete": False},
]


class ConsentCreateRequest(BaseModel):
    policy_type: Literal["privacy_policy", "terms_of_service", "optional_communications"]
    policy_version: str = Field(default="2026-12-v1-draft", min_length=3, max_length=40)
    accepted: bool = True


class ConsentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    policy_type: str
    policy_version: str
    accepted: bool
    accepted_at: datetime


class AccountDeletionCreateRequest(BaseModel):
    request_type: Literal["deactivation", "deletion"] = "deletion"
    reason: Optional[str] = Field(default=None, max_length=1000)


class AccountDeletionRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    request_type: str
    reason: Optional[str] = None
    status: str
    retained_financial_records_count: int
    review_notes: Optional[str] = None
    created_at: datetime
    reviewed_at: Optional[datetime] = None


@router.get("/notice")
def get_privacy_notice():
    return {
        "status": "draft_pending_legal_review",
        "policy_versions": DRAFT_POLICY_VERSIONS,
        "summary": (
            "KrishiConnect collects only the minimum information required to operate agricultural "
            "marketplace orders, delivery logistics, FarmTrust verification, and statutory financial records. "
            "Personal phone and email details are never shared in public listings or order-chat APIs."
        ),
        "retention_schedule": RETENTION_SCHEDULE,
    }


@router.post("/consent", response_model=ConsentOut, status_code=status.HTTP_201_CREATED)
def record_user_consent(
    payload: ConsentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConsentOut:
    row = UserConsent(
        user_id=current_user.id,
        policy_type=payload.policy_type,
        policy_version=payload.policy_version,
        accepted=payload.accepted,
    )
    db.add(row)
    db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="privacy.consent_recorded",
            target_type="user_consent",
            target_id=row.id,
            details=f"{payload.policy_type}@{payload.policy_version} accepted={payload.accepted}",
        )
    )
    db.commit()
    db.refresh(row)
    return ConsentOut.model_validate(row)


@router.get("/consents", response_model=List[ConsentOut])
def list_my_consents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ConsentOut]:
    rows = (
        db.query(UserConsent)
        .filter(UserConsent.user_id == current_user.id)
        .order_by(UserConsent.accepted_at.desc())
        .all()
    )
    return [ConsentOut.model_validate(r) for r in rows]


@router.get("/my-data")
def get_my_personal_data_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return only the authenticated user's own personal data summary."""
    orders_count = db.query(ParentOrder).filter(ParentOrder.buyer_id == current_user.id).count()
    reviews_count = db.query(Review).filter(Review.reviewer_id == current_user.id).count()
    tickets_count = db.query(SupportTicket).filter(SupportTicket.user_id == current_user.id).count()
    prefs = db.get(NotificationPreference, current_user.id)
    consents = (
        db.query(UserConsent)
        .filter(UserConsent.user_id == current_user.id)
        .order_by(UserConsent.accepted_at.desc())
        .all()
    )
    return {
        "profile": {
            "id": current_user.id,
            "full_name": current_user.full_name,
            "email": current_user.email,
            "phone": current_user.phone,
            "role": current_user.role,
            "district": current_user.district,
            "state": current_user.state,
            "status": current_user.status,
        },
        "activity_counts": {
            "orders_count": orders_count,
            "reviews_written_count": reviews_count,
            "support_tickets_count": tickets_count,
        },
        "notification_preferences_configured": prefs is not None,
        "consents": [ConsentOut.model_validate(c).model_dump() for c in consents],
    }


@router.post("/account-request", response_model=AccountDeletionRequestOut, status_code=status.HTTP_201_CREATED)
def submit_account_deletion_or_deactivation_request(
    payload: AccountDeletionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccountDeletionRequestOut:
    existing_open = (
        db.query(AccountDeletionRequest)
        .filter(
            AccountDeletionRequest.user_id == current_user.id,
            AccountDeletionRequest.status == "pending_review",
        )
        .first()
    )
    if existing_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have a pending account deactivation/deletion request.",
        )

    orders_cnt = db.query(ParentOrder).filter(ParentOrder.buyer_id == current_user.id).count()
    ledger_cnt = db.query(FinancialLedgerEntry).filter(FinancialLedgerEntry.user_id == current_user.id).count()

    req = AccountDeletionRequest(
        user_id=current_user.id,
        request_type=payload.request_type,
        reason=payload.reason.strip() if payload.reason else None,
        status="pending_review",
        retained_financial_records_count=orders_cnt + ledger_cnt,
    )
    db.add(req)
    db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="privacy.account_request_submitted",
            target_type="account_deletion_request",
            target_id=req.id,
            details=f"type={payload.request_type}, retained_records={req.retained_financial_records_count}",
        )
    )
    db.commit()
    db.refresh(req)
    return AccountDeletionRequestOut.model_validate(req)


@router.get("/account-requests", response_model=List[AccountDeletionRequestOut])
def list_my_account_requests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[AccountDeletionRequestOut]:
    rows = (
        db.query(AccountDeletionRequest)
        .filter(AccountDeletionRequest.user_id == current_user.id)
        .order_by(AccountDeletionRequest.created_at.desc())
        .all()
    )
    return [AccountDeletionRequestOut.model_validate(r) for r in rows]
