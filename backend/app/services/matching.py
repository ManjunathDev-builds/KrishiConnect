import json
from typing import List, Tuple

from sqlalchemy.orm import Session

from app.models.consumer import DemandRequest
from app.models.matching import MatchResult
from app.models.product import FarmerListing, FarmTrustStatus, ListingStatus
from app.models.user import User
from app.schemas.matching import (
    DemandMatchResponse,
    FarmerMatchOption,
    SmartMatchAllocation,
    SmartMatchPlan,
)
from app.services.distance import estimate_delivery_cost, estimate_road_distance_km


def _is_grade_compatible(required_grade: str | None, listing_grade: str) -> bool:
    if not required_grade:
        return True
    if required_grade == "organic":
        return listing_grade == "organic"
    if required_grade == "grade_a":
        return listing_grade in ("grade_a", "organic")
    return True


def run_demand_matching(db: Session, demand: DemandRequest) -> DemandMatchResponse:
    """Evaluate eligible farmer listings and produce Smart Match + Choose-Your-Farmer options."""
    term = f"%{demand.product_name.strip()}%"
    candidates: List[Tuple[FarmerListing, User]] = (
        db.query(FarmerListing, User)
        .join(User, FarmerListing.farmer_id == User.id)
        .filter(
            FarmerListing.listing_status == ListingStatus.ACTIVE.value,
            FarmerListing.available_quantity > 0,
            FarmerListing.unit == demand.unit,
            FarmerListing.product_name.ilike(term),
        )
        .all()
    )

    if demand.category_id:
        candidates = [c for c in candidates if c[0].category_id == demand.category_id]

    candidates = [c for c in candidates if _is_grade_compatible(demand.quality_grade, c[0].quality_grade)]

    options: List[FarmerMatchOption] = []
    for listing, farmer in candidates:
        dist_km = estimate_road_distance_km(listing.pickup_location, demand.delivery_location)
        suggested_qty = min(demand.required_quantity, listing.available_quantity)
        delivery_fee = estimate_delivery_cost(dist_km, suggested_qty, demand.urgency)
        items_cost = round(suggested_qty * listing.asking_price, 2)
        total_cost = round(items_cost + delivery_fee, 2)

        options.append(
            FarmerMatchOption(
                listing_id=listing.id,
                farmer_id=farmer.id,
                farmer_name=farmer.full_name,
                farm_location=listing.farm_location,
                pickup_location=listing.pickup_location,
                product_name=listing.product_name,
                unit=listing.unit,
                asking_price=listing.asking_price,
                available_quantity=listing.available_quantity,
                quality_grade=listing.quality_grade,
                verification_status=listing.verification_status,
                estimated_distance_km=dist_km,
                estimated_delivery_fee=delivery_fee,
                suggested_quantity=suggested_qty,
                items_cost=items_cost,
                total_cost=total_cost,
                can_fulfill_full_quantity=listing.available_quantity >= demand.required_quantity,
                is_preferred_farmer=bool(demand.preferred_farmer_id and farmer.id == demand.preferred_farmer_id),
            )
        )

    # Rank options: preferred farmer first, then lowest effective delivered cost per unit, then FarmTrust verified
    options.sort(
        key=lambda o: (
            not o.is_preferred_farmer,
            o.total_cost / max(o.suggested_quantity, 1.0),
            o.verification_status != FarmTrustStatus.VERIFIED.value,
            o.estimated_distance_km,
        )
    )

    warnings: List[str] = []
    allocations: List[SmartMatchAllocation] = []

    if not options:
        warnings.append("No eligible active farmer listings match your product, unit, and quality criteria.")
        smart_plan = SmartMatchPlan(
            is_fully_matched=False,
            requires_split_delivery=False,
            total_matched_quantity=0.0,
            shortfall_quantity=demand.required_quantity,
            items_subtotal=0.0,
            delivery_total=0.0,
            grand_total=0.0,
            within_budget=True if demand.max_budget is not None else None,
            allocations=[],
        )
    else:
        # Prefer a single farmer if one can fulfill the full quantity cleanly
        full_options = [o for o in options if o.can_fulfill_full_quantity]
        if full_options:
            best = min(
                full_options,
                key=lambda o: (not o.is_preferred_farmer, o.total_cost),
            )
            allocations.append(
                SmartMatchAllocation(
                    listing_id=best.listing_id,
                    farmer_id=best.farmer_id,
                    farmer_name=best.farmer_name,
                    product_name=best.product_name,
                    unit=best.unit,
                    quality_grade=best.quality_grade,
                    verification_status=best.verification_status,
                    quantity=demand.required_quantity,
                    asking_price=best.asking_price,
                    items_cost=round(demand.required_quantity * best.asking_price, 2),
                    estimated_distance_km=best.estimated_distance_km,
                    estimated_delivery_fee=best.estimated_delivery_fee,
                )
            )
        else:
            remaining = demand.required_quantity
            for opt in options:
                if remaining <= 0:
                    break
                take = min(remaining, opt.available_quantity)
                d_fee = estimate_delivery_cost(opt.estimated_distance_km, take, demand.urgency)
                allocations.append(
                    SmartMatchAllocation(
                        listing_id=opt.listing_id,
                        farmer_id=opt.farmer_id,
                        farmer_name=opt.farmer_name,
                        product_name=opt.product_name,
                        unit=opt.unit,
                        quality_grade=opt.quality_grade,
                        verification_status=opt.verification_status,
                        quantity=take,
                        asking_price=opt.asking_price,
                        items_cost=round(take * opt.asking_price, 2),
                        estimated_distance_km=opt.estimated_distance_km,
                        estimated_delivery_fee=d_fee,
                    )
                )
                remaining = round(remaining - take, 4)

        total_qty = round(sum(a.quantity for a in allocations), 4)
        shortfall = round(max(0.0, demand.required_quantity - total_qty), 4)
        items_sub = round(sum(a.items_cost for a in allocations), 2)
        del_total = round(sum(a.estimated_delivery_fee for a in allocations), 2)
        grand = round(items_sub + del_total, 2)
        within_budget = (grand <= demand.max_budget) if demand.max_budget is not None else None

        if shortfall > 0:
            warnings.append(f"Only {total_qty} {demand.unit} available across matching farmers (shortfall: {shortfall}).")
        if within_budget is False:
            warnings.append(f"Estimated total ₹{grand} exceeds your max budget of ₹{demand.max_budget}.")
        if len(allocations) > 1:
            warnings.append("Fulfilling full quantity requires splitting across multiple farmers.")

        smart_plan = SmartMatchPlan(
            is_fully_matched=shortfall == 0,
            requires_split_delivery=len(allocations) > 1,
            total_matched_quantity=total_qty,
            shortfall_quantity=shortfall,
            items_subtotal=items_sub,
            delivery_total=del_total,
            grand_total=grand,
            within_budget=within_budget,
            allocations=allocations,
        )

    # Persist match snapshot for transparency & audit
    snapshot = MatchResult(
        demand_id=demand.id,
        mode="smart_match",
        total_matched_quantity=smart_plan.total_matched_quantity,
        estimated_items_cost=smart_plan.items_subtotal,
        estimated_delivery_cost=smart_plan.delivery_total,
        estimated_total_cost=smart_plan.grand_total,
        allocations_json=json.dumps([a.model_dump() for a in smart_plan.allocations]),
    )
    db.add(snapshot)
    db.commit()

    return DemandMatchResponse(
        demand_id=demand.id,
        product_name=demand.product_name,
        required_quantity=demand.required_quantity,
        unit=demand.unit,
        max_budget=demand.max_budget,
        smart_match=smart_plan,
        choose_farmer_options=options,
        warnings=warnings,
    )
