from typing import List, Optional

from pydantic import BaseModel, Field


class FarmerMatchOption(BaseModel):
    listing_id: str
    farmer_id: str
    farmer_name: str
    farm_location: str
    pickup_location: str
    product_name: str
    unit: str
    asking_price: float
    available_quantity: float
    quality_grade: str
    verification_status: str
    estimated_distance_km: float
    estimated_delivery_fee: float
    suggested_quantity: float
    items_cost: float
    total_cost: float
    can_fulfill_full_quantity: bool
    is_preferred_farmer: bool
    meets_deadline: bool = True
    match_reason: str = ""


class SmartMatchAllocation(BaseModel):
    listing_id: str
    farmer_id: str
    farmer_name: str
    product_name: str
    unit: str
    quality_grade: str
    verification_status: str
    quantity: float
    asking_price: float
    items_cost: float
    estimated_distance_km: float
    estimated_delivery_fee: float
    meets_deadline: bool = True
    match_reason: str = ""


class SmartMatchPlan(BaseModel):
    is_fully_matched: bool
    requires_split_delivery: bool
    total_matched_quantity: float
    shortfall_quantity: float
    items_subtotal: float
    delivery_total: float
    grand_total: float
    within_budget: Optional[bool] = None
    allocations: List[SmartMatchAllocation]


class DemandMatchResponse(BaseModel):
    demand_id: str
    product_name: str
    required_quantity: float
    unit: str
    max_budget: Optional[float] = None
    smart_match: SmartMatchPlan
    choose_farmer_options: List[FarmerMatchOption]
    alternatives: List[FarmerMatchOption] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class ConfirmAllocationItem(BaseModel):
    listing_id: str
    quantity: float = Field(gt=0)


class ConfirmMatchToCartRequest(BaseModel):
    demand_id: Optional[str] = None
    accept_split_delivery: bool = True
    items: List[ConfirmAllocationItem] = Field(min_length=1)
