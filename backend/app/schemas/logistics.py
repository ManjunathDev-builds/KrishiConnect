from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


VehicleTypeLiteral = Literal["mini_truck", "pickup_van", "tempo", "two_wheeler", "refrigerated_van"]
DeliveryModeLiteral = Literal["direct", "collection_centre", "consolidated", "regional_hub", "bulk"]
DeliveryStageLiteral = Literal[
    "picked_up",
    "at_collection_centre",
    "in_transit",
    "out_for_delivery",
    "delivered",
    "failed",
]


class VehicleCreate(BaseModel):
    vehicle_type: VehicleTypeLiteral
    registration_number: str = Field(min_length=4, max_length=30)
    capacity_kg: float = Field(gt=0)


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    partner_id: str
    vehicle_type: str
    registration_number: str
    capacity_kg: float
    is_active: bool


class CollectionCentreCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    village_or_town: str = Field(min_length=2, max_length=120)
    district: str = Field(min_length=2, max_length=100)
    state: str = Field(default="Karnataka", max_length=100)
    storage_capacity_kg: float = Field(gt=0)
    supported_categories: str = Field(default="all", max_length=255)
    is_regional_hub: bool = False


class CollectionCentreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    village_or_town: str
    district: str
    state: str
    storage_capacity_kg: float
    supported_categories: str
    operating_status: str
    is_regional_hub: bool


class AvailableDeliveryJobOut(BaseModel):
    suborder_id: str
    suborder_number: str
    pickup_location: str
    dropoff_location: str
    estimated_distance_km: float
    total_weight_kg: float = 0.0
    recommended_mode: str
    estimated_earnings: float
    suborder_status: str


class ClaimDeliveryRequest(BaseModel):
    vehicle_id: Optional[str] = None
    collection_centre_id: Optional[str] = None
    delivery_mode: Optional[DeliveryModeLiteral] = None


class DeliveryStageUpdate(BaseModel):
    stage: DeliveryStageLiteral
    proof_note: Optional[str] = Field(default=None, max_length=500)


class DeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    suborder_id: str
    partner_id: str
    vehicle_id: Optional[str] = None
    collection_centre_id: Optional[str] = None
    delivery_mode: str
    pickup_location: str
    dropoff_location: str
    estimated_distance_km: float
    estimated_cost: float
    partner_earnings: float
    stage: str
    is_live_tracking: bool = False
    tracking_note: str = "Estimated / simulated tracking (live GPS not configured)"
    pickup_proof_note: Optional[str] = None
    delivery_proof_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime
