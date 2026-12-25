from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


UrgencyLiteral = Literal["standard", "express", "flexible"]
QualityGradeLiteral = Literal["grade_a", "grade_b", "organic", "standard"]
UnitLiteral = Literal["kg", "quintal", "ton", "liter", "dozen", "bundle", "piece"]


class ConsumerProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    delivery_address: Optional[str] = None
    city: Optional[str] = None
    pincode: Optional[str] = None


class ConsumerProfileUpdate(BaseModel):
    delivery_address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, max_length=100)
    pincode: Optional[str] = Field(default=None, max_length=10)


class MarketplaceListingOut(BaseModel):
    id: str
    farmer_id: str
    farmer_name: str
    farmer_district: Optional[str] = None
    category_id: str
    category_slug: Optional[str] = None
    category_name: Optional[str] = None
    product_name: str
    description: Optional[str] = None
    photo_urls: List[str] = Field(default_factory=list)
    available_quantity: float
    unit: str
    asking_price: float
    quality_grade: str
    harvest_date: Optional[date] = None
    availability_date: Optional[date] = None
    farm_location: str
    pickup_location: str
    verification_status: str


class DemandCreate(BaseModel):
    product_name: str = Field(min_length=2, max_length=150)
    category_id: Optional[str] = None
    required_quantity: float = Field(gt=0)
    unit: UnitLiteral = "kg"
    quality_grade: Optional[QualityGradeLiteral] = None
    max_budget: Optional[float] = Field(default=None, gt=0)
    delivery_location: str = Field(min_length=2, max_length=200)
    required_delivery_date: Optional[date] = None
    urgency: UrgencyLiteral = "standard"
    preferred_farmer_id: Optional[str] = None


class DemandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    requester_id: str
    category_id: Optional[str] = None
    product_name: str
    required_quantity: float
    unit: str
    quality_grade: Optional[str] = None
    max_budget: Optional[float] = None
    delivery_location: str
    required_delivery_date: Optional[date] = None
    urgency: str
    preferred_farmer_id: Optional[str] = None
    status: str
    created_at: datetime


class CartItemAdd(BaseModel):
    listing_id: str
    quantity: float = Field(gt=0)


class CartItemUpdate(BaseModel):
    quantity: float = Field(gt=0)


class CartItemOut(BaseModel):
    id: str
    listing_id: str
    product_name: str
    unit: str
    asking_price: float
    quality_grade: str
    quantity: float
    available_quantity: float
    line_total: float
    verification_status: str


class FarmerCartGroup(BaseModel):
    farmer_id: str
    farmer_name: str
    pickup_location: str
    items: List[CartItemOut]
    items_subtotal: float
    estimated_delivery_fee: float
    group_total: float


class CartSummaryOut(BaseModel):
    groups: List[FarmerCartGroup]
    total_items: int
    items_subtotal: float
    estimated_delivery_total: float
    premium_discount: float = 0.0
    grand_total: float
