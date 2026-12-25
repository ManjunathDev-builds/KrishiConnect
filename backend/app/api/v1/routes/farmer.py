import json
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.product import FarmerListing, ListingStatus, ProductCategory
from app.models.user import FarmerProfile, User, UserRole
from app.schemas.farmer import (
    FarmerListingCreate,
    FarmerListingOut,
    FarmerListingUpdate,
    FarmerProfileOut,
    FarmerProfileUpdate,
)

router = APIRouter(
    prefix="/farmer",
    tags=["Farmer"],
    dependencies=[Depends(require_roles(UserRole.FARMER.value))],
)


def _to_listing_out(listing: FarmerListing) -> FarmerListingOut:
    try:
        photos = json.loads(listing.photo_urls_json or "[]")
        if not isinstance(photos, list):
            photos = []
    except Exception:
        photos = []

    return FarmerListingOut(
        id=listing.id,
        farmer_id=listing.farmer_id,
        category_id=listing.category_id,
        category_slug=listing.category.slug if listing.category else None,
        category_name=listing.category.name_en if listing.category else None,
        product_name=listing.product_name,
        description=listing.description,
        photo_urls=photos,
        available_quantity=listing.available_quantity,
        reserved_quantity=listing.reserved_quantity,
        unit=listing.unit,
        asking_price=listing.asking_price,
        quality_grade=listing.quality_grade,
        harvest_date=listing.harvest_date,
        availability_date=listing.availability_date,
        farm_location=listing.farm_location,
        pickup_location=listing.pickup_location,
        verification_status=listing.verification_status,
        listing_status=listing.listing_status,
        created_at=listing.created_at,
        updated_at=listing.updated_at,
    )


@router.get("/profile", response_model=FarmerProfileOut)
def get_farmer_profile(
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> FarmerProfileOut:
    profile = db.query(FarmerProfile).filter(FarmerProfile.user_id == current_user.id).first()
    if not profile:
        profile = FarmerProfile(user_id=current_user.id, district=current_user.district)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return FarmerProfileOut.model_validate(profile)


@router.patch("/profile", response_model=FarmerProfileOut)
def update_farmer_profile(
    payload: FarmerProfileUpdate,
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> FarmerProfileOut:
    profile = db.query(FarmerProfile).filter(FarmerProfile.user_id == current_user.id).first()
    if not profile:
        profile = FarmerProfile(user_id=current_user.id)
        db.add(profile)

    for field in ("farm_name", "village", "taluk", "district", "pincode", "bio"):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val.strip())

    if payload.district is not None:
        current_user.district = payload.district.strip()
        db.add(current_user)

    db.add(profile)
    db.commit()
    db.refresh(profile)
    return FarmerProfileOut.model_validate(profile)


@router.get("/listings", response_model=List[FarmerListingOut])
def list_my_listings(
    listing_status: Optional[str] = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> List[FarmerListingOut]:
    query = (
        db.query(FarmerListing)
        .options(joinedload(FarmerListing.category))
        .filter(FarmerListing.farmer_id == current_user.id)
    )
    if listing_status:
        query = query.filter(FarmerListing.listing_status == listing_status)
    else:
        query = query.filter(FarmerListing.listing_status != ListingStatus.ARCHIVED.value)

    rows = query.order_by(FarmerListing.updated_at.desc()).all()
    return [_to_listing_out(r) for r in rows]


@router.post("/listings", response_model=FarmerListingOut, status_code=status.HTTP_201_CREATED)
def create_listing(
    payload: FarmerListingCreate,
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> FarmerListingOut:
    category = db.get(ProductCategory, payload.category_id)
    if not category or not category.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or inactive product category.",
        )

    initial_status = (
        ListingStatus.SOLD_OUT.value if payload.available_quantity == 0 else ListingStatus.ACTIVE.value
    )
    listing = FarmerListing(
        farmer_id=current_user.id,
        category_id=category.id,
        product_name=payload.product_name.strip(),
        description=payload.description.strip() if payload.description else None,
        photo_urls_json=json.dumps(payload.photo_urls),
        available_quantity=payload.available_quantity,
        reserved_quantity=0.0,
        unit=payload.unit,
        asking_price=payload.asking_price,
        quality_grade=payload.quality_grade,
        harvest_date=payload.harvest_date,
        availability_date=payload.availability_date,
        farm_location=payload.farm_location.strip(),
        pickup_location=payload.pickup_location.strip(),
        listing_status=initial_status,
    )
    db.add(listing)
    db.commit()
    db.refresh(listing)
    listing.category = category
    return _to_listing_out(listing)


@router.patch("/listings/{listing_id}", response_model=FarmerListingOut)
def update_listing(
    listing_id: str,
    payload: FarmerListingUpdate,
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> FarmerListingOut:
    listing = (
        db.query(FarmerListing)
        .options(joinedload(FarmerListing.category))
        .filter(FarmerListing.id == listing_id)
        .first()
    )
    if not listing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found.")

    if listing.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only manage your own product listings.",
        )

    if payload.product_name is not None:
        listing.product_name = payload.product_name.strip()
    if payload.description is not None:
        listing.description = payload.description.strip()
    if payload.photo_urls is not None:
        listing.photo_urls_json = json.dumps(payload.photo_urls)
    if payload.available_quantity is not None:
        listing.available_quantity = payload.available_quantity
        if payload.available_quantity == 0 and payload.listing_status is None:
            listing.listing_status = ListingStatus.SOLD_OUT.value
        elif payload.available_quantity > 0 and listing.listing_status == ListingStatus.SOLD_OUT.value:
            listing.listing_status = ListingStatus.ACTIVE.value
    if payload.unit is not None:
        listing.unit = payload.unit
    if payload.asking_price is not None:
        listing.asking_price = payload.asking_price
    if payload.quality_grade is not None:
        listing.quality_grade = payload.quality_grade
    if payload.harvest_date is not None:
        listing.harvest_date = payload.harvest_date
    if payload.availability_date is not None:
        listing.availability_date = payload.availability_date
    if payload.farm_location is not None:
        listing.farm_location = payload.farm_location.strip()
    if payload.pickup_location is not None:
        listing.pickup_location = payload.pickup_location.strip()
    if payload.listing_status is not None:
        listing.listing_status = payload.listing_status

    db.add(listing)
    db.commit()
    db.refresh(listing)
    return _to_listing_out(listing)


@router.delete("/listings/{listing_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_listing(
    listing_id: str,
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> None:
    listing = db.get(FarmerListing, listing_id)
    if not listing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Listing not found.")

    if listing.farmer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only archive your own product listings.",
        )

    listing.listing_status = ListingStatus.ARCHIVED.value
    db.add(listing)
    db.commit()
