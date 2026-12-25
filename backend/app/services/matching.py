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


def _build_match_reason(
    *,
    is_preferred: bool,
    verified: bool,
    can_full: bool,
    dist_km: float,
    unit_delivered_cost: float,
    unit: str,
    meets_deadline: bool,
) -> str:
    reasons: List[str] = []
    if is_preferred:
        reasons.append("Preferred farmer")
    if can_full:
        reasons.append("Full quantity available")
    else:
        reasons.append("Partial stock contribution")
    reasons.append(f"Est. ₹{unit_delivered_cost:.2f}/{unit} delivered")
    reasons.append(f"{dist_km} km road est.")
    if verified:
        reasons.append("FarmTrust verified")
    if not meets_deadline:
        reasons.append("Available after requested date")
    return " • ".join(reasons)


def _to_option(listing: FarmerListing, farmer: User, demand: DemandRequest) -> FarmerMatchOption:
    dist_km = estimate_road_distance_km(listing.pickup_location, demand.delivery_location)
    suggested_qty = min(demand.required_quantity, listing.available_quantity)
    delivery_fee = estimate_delivery_cost(dist_km, suggested_qty, demand.urgency)
    items_cost = round(suggested_qty * listing.asking_price, 2)
    total_cost = round(items_cost + delivery_fee, 2)
    meets_deadline = True
    if demand.required_delivery_date and listing.availability_date:
        meets_deadline = listing.availability_date <= demand.required_delivery_date
    is_pref = bool(demand.preferred_farmer_id and farmer.id == demand.preferred_farmer_id)
    verified = listing.verification_status == FarmTrustStatus.VERIFIED.value
    can_full = listing.available_quantity >= demand.required_quantity
    unit_deliv = total_cost / max(suggested_qty, 1.0)
    return FarmerMatchOption(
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
        can_fulfill_full_quantity=can_full,
        is_preferred_farmer=is_pref,
        meets_deadline=meets_deadline,
        match_reason=_build_match_reason(
            is_preferred=is_pref,
            verified=verified,
            can_full=can_full,
            dist_km=dist_km,
            unit_delivered_cost=unit_deliv,
            unit=listing.unit,
            meets_deadline=meets_deadline,
        ),
    )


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

    options: List[FarmerMatchOption] = [_to_option(listing, farmer, demand) for listing, farmer in candidates]

    # Rank options: deadline-compatible first, preferred farmer, lowest delivered cost per unit, FarmTrust verified
    options.sort(
        key=lambda o: (
            not o.meets_deadline,
            not o.is_preferred_farmer,
            o.total_cost / max(o.suggested_quantity, 1.0),
            o.verification_status != FarmTrustStatus.VERIFIED.value,
            o.estimated_distance_km,
        )
    )

    warnings: List[str] = []
    allocations: List[SmartMatchAllocation] = []
    alternatives: List[FarmerMatchOption] = []

    if not options:
        warnings.append("No eligible active farmer listings match your product, unit, and quality criteria.")
        # Provide alternatives (different grade/unit or same category) when no exact match exists
        alt_query = (
            db.query(FarmerListing, User)
            .join(User, FarmerListing.farmer_id == User.id)
            .filter(
                FarmerListing.listing_status == ListingStatus.ACTIVE.value,
                FarmerListing.available_quantity > 0,
            )
        )
        if demand.category_id:
            alt_rows = alt_query.filter(FarmerListing.category_id == demand.category_id).limit(5).all()
        else:
            alt_rows = alt_query.filter(FarmerListing.product_name.ilike(term)).limit(5).all()
            if not alt_rows:
                alt_rows = alt_query.limit(5).all()
        alternatives = [_to_option(l, f, demand) for l, f in alt_rows]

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
                    meets_deadline=best.meets_deadline,
                    match_reason=best.match_reason,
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
                        meets_deadline=opt.meets_deadline,
                        match_reason=opt.match_reason,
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
        alternatives=alternatives,
        warnings=warnings,
    )
