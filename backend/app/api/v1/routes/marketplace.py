import json
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.db.session import get_db
from app.models.product import FarmerListing, FarmTrustStatus, ListingStatus, ProductCategory
from app.models.user import User
from app.schemas.consumer import MarketplaceListingOut

router = APIRouter(prefix="/marketplace", tags=["Marketplace"])


@router.get("/listings", response_model=List[MarketplaceListingOut])
def browse_listings(
    q: Optional[str] = Query(default=None, description="Search product name or description"),
    category_id: Optional[str] = Query(default=None),
    category_slug: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None, description="Filter by district or farm location"),
    quality_grade: Optional[str] = Query(default=None),
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    verified_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> List[MarketplaceListingOut]:
    query = (
        db.query(FarmerListing, User)
        .join(User, FarmerListing.farmer_id == User.id)
        .options(joinedload(FarmerListing.category))
        .filter(
            FarmerListing.listing_status == ListingStatus.ACTIVE.value,
            FarmerListing.available_quantity > 0,
        )
    )

    if q:
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                FarmerListing.product_name.ilike(term),
                FarmerListing.description.ilike(term),
            )
        )

    if category_id:
        query = query.filter(FarmerListing.category_id == category_id)
    elif category_slug:
        query = query.join(ProductCategory, FarmerListing.category_id == ProductCategory.id).filter(
            ProductCategory.slug == category_slug
        )

    if location:
        loc_term = f"%{location.strip()}%"
        query = query.filter(
            or_(
                FarmerListing.farm_location.ilike(loc_term),
                FarmerListing.pickup_location.ilike(loc_term),
                User.district.ilike(loc_term),
            )
        )

    if quality_grade:
        query = query.filter(FarmerListing.quality_grade == quality_grade)
    if min_price is not None:
        query = query.filter(FarmerListing.asking_price >= min_price)
    if max_price is not None:
        query = query.filter(FarmerListing.asking_price <= max_price)
    if verified_only:
        query = query.filter(FarmerListing.verification_status == FarmTrustStatus.VERIFIED.value)

    rows = query.order_by(FarmerListing.updated_at.desc()).offset(offset).limit(limit).all()
    results: List[MarketplaceListingOut] = []
    for listing, farmer in rows:
        try:
            photos = json.loads(listing.photo_urls_json or "[]")
            if not isinstance(photos, list):
                photos = []
        except Exception:
            photos = []

        results.append(
            MarketplaceListingOut(
                id=listing.id,
                farmer_id=listing.farmer_id,
                farmer_name=farmer.full_name,
                farmer_district=farmer.district,
                category_id=listing.category_id,
                category_slug=listing.category.slug if listing.category else None,
                category_name=listing.category.name_en if listing.category else None,
                product_name=listing.product_name,
                description=listing.description,
                photo_urls=photos,
                available_quantity=listing.available_quantity,
                unit=listing.unit,
                asking_price=listing.asking_price,
                quality_grade=listing.quality_grade,
                harvest_date=listing.harvest_date,
                availability_date=listing.availability_date,
                farm_location=listing.farm_location,
                pickup_location=listing.pickup_location,
                verification_status=listing.verification_status,
            )
        )
    return results
