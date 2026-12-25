from typing import List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.support import SupportTicket
from app.models.user import User
from app.schemas.owner import SupportTicketOut

router = APIRouter(prefix="/support", tags=["Support & Disputes"])


class SupportTicketCreate(BaseModel):
    order_id: Optional[str] = None
    subject: str = Field(min_length=3, max_length=150)
    description: str = Field(min_length=5, max_length=2000)


@router.post("/tickets", response_model=SupportTicketOut, status_code=status.HTTP_201_CREATED)
def create_support_ticket(
    payload: SupportTicketCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SupportTicketOut:
    ticket = SupportTicket(
        user_id=current_user.id,
        order_id=payload.order_id,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return SupportTicketOut.model_validate(ticket)


@router.get("/my-tickets", response_model=List[SupportTicketOut])
def list_my_support_tickets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[SupportTicketOut]:
    rows = (
        db.query(SupportTicket)
        .filter(SupportTicket.user_id == current_user.id)
        .order_by(SupportTicket.created_at.desc())
        .all()
    )
    return [SupportTicketOut.model_validate(r) for r in rows]
