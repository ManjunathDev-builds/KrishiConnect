from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.logistics import Delivery
from app.models.order import FarmerSuborder, ParentOrder
from app.models.support import OrderMessage, SupportTicket
from app.models.user import User, UserRole
from app.schemas.owner import SupportTicketOut

router = APIRouter(prefix="/support", tags=["Support & Disputes"])

TicketCategoryLiteral = Literal["general", "order_issue", "payment_refund", "delivery", "farmtrust"]
TicketPriorityLiteral = Literal["low", "medium", "high"]


class SupportTicketCreate(BaseModel):
    order_id: Optional[str] = None
    category: TicketCategoryLiteral = "general"
    priority: TicketPriorityLiteral = "medium"
    subject: str = Field(min_length=3, max_length=150)
    description: str = Field(min_length=5, max_length=2000)
    attachment_url: Optional[str] = Field(default=None, max_length=300)


class OrderMessageCreate(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class OrderMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    sender_id: str
    sender_name: str
    sender_role: str
    message: str
    created_at: datetime


@router.post("/tickets", response_model=SupportTicketOut, status_code=status.HTTP_201_CREATED)
def create_support_ticket(
    payload: SupportTicketCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SupportTicketOut:
    if payload.attachment_url and not payload.attachment_url.startswith("/api/v1/uploads/products/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Attachment must be a validated upload URL.",
        )

    ticket = SupportTicket(
        user_id=current_user.id,
        order_id=payload.order_id,
        category=payload.category,
        priority=payload.priority,
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        attachment_url=payload.attachment_url,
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


def _verify_order_message_access(db: Session, order_id: str, user: User) -> ParentOrder:
    order = db.get(ParentOrder, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if user.role == UserRole.OWNER.value or order.buyer_id == user.id:
        return order

    suborders = db.query(FarmerSuborder).filter(FarmerSuborder.parent_order_id == order.id).all()
    farmer_ids = {s.farmer_id for s in suborders}
    if user.id in farmer_ids:
        return order

    sub_ids = [s.id for s in suborders]
    if sub_ids:
        assigned = db.query(Delivery).filter(Delivery.suborder_id.in_(sub_ids), Delivery.partner_id == user.id).first()
        if assigned:
            return order

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not a participant of this order.",
    )


@router.get("/orders/{order_id}/messages", response_model=List[OrderMessageOut])
def list_order_messages(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[OrderMessageOut]:
    _verify_order_message_access(db, order_id, current_user)
    rows = (
        db.query(OrderMessage, User.full_name)
        .join(User, User.id == OrderMessage.sender_id)
        .filter(OrderMessage.order_id == order_id)
        .order_by(OrderMessage.created_at.asc())
        .all()
    )
    return [
        OrderMessageOut(
            id=m.id,
            order_id=m.order_id,
            sender_id=m.sender_id,
            sender_name=fname,
            sender_role=m.sender_role,
            message=m.message,
            created_at=m.created_at,
        )
        for m, fname in rows
    ]


@router.post("/orders/{order_id}/messages", response_model=OrderMessageOut, status_code=status.HTTP_201_CREATED)
def send_order_message(
    order_id: str,
    payload: OrderMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderMessageOut:
    _verify_order_message_access(db, order_id, current_user)
    msg = OrderMessage(
        order_id=order_id,
        sender_id=current_user.id,
        sender_role=current_user.role,
        message=payload.message.strip(),
    )
    db.add(msg)
    db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="order.message_sent",
            target_type="order",
            target_id=order_id,
            details=f"Message {msg.id} sent by role={current_user.role}",
        )
    )
    db.commit()
    db.refresh(msg)
    return OrderMessageOut(
        id=msg.id,
        order_id=msg.order_id,
        sender_id=msg.sender_id,
        sender_name=current_user.full_name,
        sender_role=msg.sender_role,
        message=msg.message,
        created_at=msg.created_at,
    )
