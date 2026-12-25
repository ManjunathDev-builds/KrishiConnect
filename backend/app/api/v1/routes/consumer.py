from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.consumer import CartItem, DemandRequest, DemandStatus
from app.models.product import FarmerListing, ListingStatus, ProductCategory
from app.models.user import ConsumerProfile, User, UserRole
from app.schemas.consumer import (
    CartItemAdd,
    CartItemOut,
    CartItemUpdate,
    CartSummaryOut,
    ConsumerProfileOut,
    ConsumerProfileUpdate,
    DemandCreate,
    DemandOut,
    FarmerCartGroup,
)
from app.services.payments import compute_premium_delivery_discount

router = APIRouter(
    prefix="/consumer",
    tags=["Consumer"],
)

ESTIMATED_DELIVERY_PER_FARMER = 35.0


@router.get("/profile", response_model=ConsumerProfileOut)
def get_consumer_profile(
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value)),
    db: Session = Depends(get_db),
) -> ConsumerProfileOut:
    profile = db.query(ConsumerProfile).filter(ConsumerProfile.user_id == current_user.id).first()
    if not profile:
        profile = ConsumerProfile(user_id=current_user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return ConsumerProfileOut.model_validate(profile)


@router.patch("/profile", response_model=ConsumerProfileOut)
def update_consumer_profile(
    payload: ConsumerProfileUpdate,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value)),
    db: Session = Depends(get_db),
) -> ConsumerProfileOut:
    profile = db.query(ConsumerProfile).filter(ConsumerProfile.user_id == current_user.id).first()
    if not profile:
        profile = ConsumerProfile(user_id=current_user.id)
        db.add(profile)

    for field in ("delivery_address", "city", "pincode"):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val.strip())

    db.add(profile)
    db.commit()
    db.refresh(profile)
    return ConsumerProfileOut.model_validate(profile)


@router.post("/demands", response_model=DemandOut, status_code=status.HTTP_201_CREATED)
def create_demand(
    payload: DemandCreate,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value)),
    db: Session = Depends(get_db),
) -> DemandOut:
    if payload.category_id:
        cat = db.get(ProductCategory, payload.category_id)
        if not cat or not cat.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid product category.")

    demand = DemandRequest(
        requester_id=current_user.id,
        requester_role=current_user.role,
        category_id=payload.category_id,
        product_name=payload.product_name.strip(),
        required_quantity=payload.required_quantity,
        unit=payload.unit,
        quality_grade=payload.quality_grade,
        max_budget=payload.max_budget,
        delivery_location=payload.delivery_location.strip(),
        required_delivery_date=payload.required_delivery_date,
        urgency=payload.urgency,
        preferred_farmer_id=payload.preferred_farmer_id,
        status=DemandStatus.OPEN.value,
    )
    db.add(demand)
    db.commit()
    db.refresh(demand)
    return DemandOut.model_validate(demand)


@router.get("/demands", response_model=List[DemandOut])
def list_my_demands(
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value)),
    db: Session = Depends(get_db),
) -> List[DemandOut]:
    rows = (
        db.query(DemandRequest)
        .filter(DemandRequest.requester_id == current_user.id)
        .order_by(DemandRequest.created_at.desc())
        .all()
    )
    return [DemandOut.model_validate(r) for r in rows]


@router.delete("/demands/{demand_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_demand(
    demand_id: str,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value)),
    db: Session = Depends(get_db),
) -> None:
    demand = db.get(DemandRequest, demand_id)
    if not demand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demand request not found.")
    if demand.requester_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    demand.status = DemandStatus.CANCELLED.value
    db.add(demand)
    db.commit()


def _build_cart_summary(db: Session, consumer_id: str) -> CartSummaryOut:
    rows = (
        db.query(CartItem, FarmerListing, User)
        .join(FarmerListing, CartItem.listing_id == FarmerListing.id)
        .join(User, FarmerListing.farmer_id == User.id)
        .filter(CartItem.consumer_id == consumer_id)
        .order_by(CartItem.created_at.asc())
        .all()
    )

    grouped: Dict[str, List[tuple[CartItem, FarmerListing, User]]] = defaultdict(list)
    for item, listing, farmer in rows:
        grouped[farmer.id].append((item, listing, farmer))

    groups: List[FarmerCartGroup] = []
    total_items = 0
    items_subtotal = 0.0
    delivery_total = 0.0

    for farmer_id, entries in grouped.items():
        farmer = entries[0][2]
        pickup_location = entries[0][1].pickup_location
        group_items: List[CartItemOut] = []
        group_sub = 0.0

        for item, listing, _ in entries:
            line_total = round(item.quantity * listing.asking_price, 2)
            group_sub += line_total
            total_items += 1
            group_items.append(
                CartItemOut(
                    id=item.id,
                    listing_id=listing.id,
                    product_name=listing.product_name,
                    unit=listing.unit,
                    asking_price=listing.asking_price,
                    quality_grade=listing.quality_grade,
                    quantity=item.quantity,
                    available_quantity=listing.available_quantity,
                    line_total=line_total,
                    verification_status=listing.verification_status,
                )
            )

        group_sub = round(group_sub, 2)
        est_delivery = ESTIMATED_DELIVERY_PER_FARMER
        items_subtotal += group_sub
        delivery_total += est_delivery
        groups.append(
            FarmerCartGroup(
                farmer_id=farmer_id,
                farmer_name=farmer.full_name,
                pickup_location=pickup_location,
                items=group_items,
                items_subtotal=group_sub,
                estimated_delivery_fee=est_delivery,
                group_total=round(group_sub + est_delivery, 2),
            )
        )

    discount = compute_premium_delivery_discount(db, consumer_id, round(delivery_total, 2))
    return CartSummaryOut(
        groups=groups,
        total_items=total_items,
        items_subtotal=round(items_subtotal, 2),
        estimated_delivery_total=round(delivery_total, 2),
        premium_discount=discount,
        grand_total=round(items_subtotal + delivery_total - discount, 2),
    )


@router.get("/cart", response_model=CartSummaryOut)
def get_cart(
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> CartSummaryOut:
    return _build_cart_summary(db, current_user.id)


@router.post("/cart", response_model=CartSummaryOut, status_code=status.HTTP_201_CREATED)
def add_to_cart(
    payload: CartItemAdd,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> CartSummaryOut:
    listing = db.get(FarmerListing, payload.listing_id)
    if not listing or listing.listing_status != ListingStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Listing is not available.",
        )

    existing = (
        db.query(CartItem)
        .filter(CartItem.consumer_id == current_user.id, CartItem.listing_id == listing.id)
        .first()
    )
    new_qty = (existing.quantity if existing else 0.0) + payload.quantity
    if new_qty > listing.available_quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Requested quantity exceeds available stock ({listing.available_quantity} {listing.unit}).",
        )

    if existing:
        existing.quantity = new_qty
        db.add(existing)
    else:
        db.add(CartItem(consumer_id=current_user.id, listing_id=listing.id, quantity=new_qty))

    db.commit()
    return _build_cart_summary(db, current_user.id)


@router.patch("/cart/{item_id}", response_model=CartSummaryOut)
def update_cart_item(
    item_id: str,
    payload: CartItemUpdate,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> CartSummaryOut:
    item = db.query(CartItem).options(joinedload(CartItem.listing)).filter(CartItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found.")
    if item.consumer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    if payload.quantity > item.listing.available_quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Requested quantity exceeds available stock ({item.listing.available_quantity} {item.listing.unit}).",
        )

    item.quantity = payload.quantity
    db.add(item)
    db.commit()
    return _build_cart_summary(db, current_user.id)


@router.delete("/cart/{item_id}", response_model=CartSummaryOut)
def remove_cart_item(
    item_id: str,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> CartSummaryOut:
    item = db.get(CartItem, item_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found.")
    if item.consumer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    db.delete(item)
    db.commit()
    return _build_cart_summary(db, current_user.id)
