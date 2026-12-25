from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.order import FarmerSuborder, ParentOrder, ParentOrderStatus, SuborderStatus
from app.models.revenue import Review
from app.models.user import User, UserRole

router = APIRouter(prefix="/reviews", tags=["Trust & Reviews"])


class ReviewCreate(BaseModel):
    order_id: str
    target_user_id: str
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=1000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_id: str
    order_number: Optional[str] = None
    reviewer_id: str
    reviewer_name: Optional[str] = None
    target_user_id: str
    rating: int
    comment: Optional[str] = None
    created_at: datetime


class UserReputationOut(BaseModel):
    user_id: str
    average_rating: Optional[float] = None
    review_count: int


@router.post("", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def submit_review(
    payload: ReviewCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewOut:
    if payload.target_user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot review yourself.")

    order = db.get(ParentOrder, payload.order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    suborders = (
        db.query(FarmerSuborder)
        .filter(FarmerSuborder.parent_order_id == order.id)
        .all()
    )
    suborder_farmers = {s.farmer_id for s in suborders}
    participants = suborder_farmers | {order.buyer_id}

    if current_user.id not in participants or payload.target_user_id not in participants:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only review participants of an order you took part in.",
        )

    # Ensure only completed orders or delivered farmer suborders can receive reviews
    farmer_id_in_pair = (
        payload.target_user_id if payload.target_user_id in suborder_farmers else current_user.id
    )
    relevant_sub = next((s for s in suborders if s.farmer_id == farmer_id_in_pair), None)
    is_eligible = order.status == ParentOrderStatus.COMPLETED.value or (
        relevant_sub is not None and relevant_sub.status == SuborderStatus.DELIVERED.value
    )
    if not is_eligible:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reviews can only be submitted after the order or delivery is completed.",
        )

    existing = (
        db.query(Review)
        .filter(
            Review.order_id == order.id,
            Review.reviewer_id == current_user.id,
            Review.target_user_id == payload.target_user_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Review already submitted.")

    review = Review(
        order_id=order.id,
        reviewer_id=current_user.id,
        target_user_id=payload.target_user_id,
        rating=payload.rating,
        comment=payload.comment.strip() if payload.comment else None,
    )
    db.add(review)
    db.commit()
    db.refresh(review)
    return ReviewOut(
        id=review.id,
        order_id=review.order_id,
        order_number=order.order_number,
        reviewer_id=review.reviewer_id,
        reviewer_name=current_user.full_name,
        target_user_id=review.target_user_id,
        rating=review.rating,
        comment=review.comment,
        created_at=review.created_at,
    )


@router.get("/user/{user_id}", response_model=UserReputationOut)
def get_user_reputation(user_id: str, db: Session = Depends(get_db)) -> UserReputationOut:
    avg_rating, count = (
        db.query(func.avg(Review.rating), func.count(Review.id))
        .filter(Review.target_user_id == user_id, Review.is_flagged.is_(False))
        .first()
    )
    return UserReputationOut(
        user_id=user_id,
        average_rating=round(float(avg_rating), 2) if avg_rating is not None else None,
        review_count=int(count or 0),
    )


@router.get("/user/{user_id}/list", response_model=List[ReviewOut])
def list_user_reviews(user_id: str, db: Session = Depends(get_db)) -> List[ReviewOut]:
    rows = (
        db.query(Review, User.full_name, ParentOrder.order_number)
        .join(User, Review.reviewer_id == User.id)
        .join(ParentOrder, Review.order_id == ParentOrder.id)
        .filter(Review.target_user_id == user_id, Review.is_flagged.is_(False))
        .order_by(Review.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        ReviewOut(
            id=rev.id,
            order_id=rev.order_id,
            order_number=order_number,
            reviewer_id=rev.reviewer_id,
            reviewer_name=reviewer_name,
            target_user_id=rev.target_user_id,
            rating=rev.rating,
            comment=rev.comment,
            created_at=rev.created_at,
        )
        for rev, reviewer_name, order_number in rows
    ]


class ReviewReportRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ReviewModerateRequest(BaseModel):
    action: Literal["unflag", "keep_hidden"]
    notes: Optional[str] = Field(default=None, max_length=500)


@router.post("/{review_id}/report")
def report_review(
    review_id: str,
    payload: ReviewReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rev = db.get(Review, review_id)
    if not rev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")
    rev.is_flagged = True
    db.add(rev)
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="review.reported",
            target_type="review",
            target_id=rev.id,
            details=payload.reason.strip(),
        )
    )
    db.commit()
    return {"id": rev.id, "is_flagged": rev.is_flagged}


@router.patch("/{review_id}/moderate")
def moderate_review(
    review_id: str,
    payload: ReviewModerateRequest,
    owner: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
):
    rev = db.get(Review, review_id)
    if not rev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found.")
    rev.is_flagged = payload.action == "keep_hidden"
    db.add(rev)
    db.add(
        AuditLog(
            actor_id=owner.id,
            action="review.moderated",
            target_type="review",
            target_id=rev.id,
            details=f"{payload.action}: {payload.notes or ''}",
        )
    )
    db.commit()
    return {"id": rev.id, "is_flagged": rev.is_flagged}
