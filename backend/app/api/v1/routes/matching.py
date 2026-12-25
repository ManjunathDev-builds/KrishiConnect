from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.v1.routes.consumer import _build_cart_summary
from app.db.session import get_db
from app.models.consumer import CartItem, DemandRequest, DemandStatus
from app.models.product import FarmerListing, ListingStatus
from app.models.user import User, UserRole
from app.schemas.consumer import CartSummaryOut
from app.schemas.matching import ConfirmMatchToCartRequest, DemandMatchResponse
from app.services.matching import run_demand_matching

router = APIRouter(
    prefix="/matching",
    tags=["Matching Engine"],
    dependencies=[Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value))],
)


@router.post("/demands/{demand_id}/run", response_model=DemandMatchResponse)
def match_demand(
    demand_id: str,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> DemandMatchResponse:
    demand = db.get(DemandRequest, demand_id)
    if not demand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demand request not found.")
    if demand.requester_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this demand.")

    return run_demand_matching(db, demand)


@router.post("/confirm-to-cart", response_model=CartSummaryOut, status_code=status.HTTP_201_CREATED)
def confirm_match_to_cart(
    payload: ConfirmMatchToCartRequest,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> CartSummaryOut:
    listings_map: dict[str, FarmerListing] = {}
    farmer_ids: set[str] = set()

    for entry in payload.items:
        listing = db.get(FarmerListing, entry.listing_id)
        if not listing or listing.listing_status != ListingStatus.ACTIVE.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Listing {entry.listing_id} is no longer active.",
            )
        if entry.quantity > listing.available_quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Requested {entry.quantity} {listing.unit} for {listing.product_name} exceeds available {listing.available_quantity}.",
            )
        listings_map[entry.listing_id] = listing
        farmer_ids.add(listing.farmer_id)

    if len(farmer_ids) > 1 and not payload.accept_split_delivery:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Multiple farmers selected. Enable split delivery or choose a single farmer.",
        )

    for entry in payload.items:
        existing = (
            db.query(CartItem)
            .filter(CartItem.consumer_id == current_user.id, CartItem.listing_id == entry.listing_id)
            .first()
        )
        if existing:
            new_qty = existing.quantity + entry.quantity
            if new_qty > listings_map[entry.listing_id].available_quantity:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Combined cart quantity exceeds available stock.",
                )
            existing.quantity = new_qty
            db.add(existing)
        else:
            db.add(CartItem(consumer_id=current_user.id, listing_id=entry.listing_id, quantity=entry.quantity))

    if payload.demand_id:
        demand = db.get(DemandRequest, payload.demand_id)
        if demand and demand.requester_id == current_user.id:
            demand.status = DemandStatus.MATCHED.value
            db.add(demand)

    db.commit()
    return _build_cart_summary(db, current_user.id)
