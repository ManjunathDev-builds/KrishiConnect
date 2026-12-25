from datetime import date, datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


QualityGradeLiteral = Literal["grade_a", "grade_b", "organic", "standard"]
ListingStatusLiteral = Literal["active", "paused", "sold_out", "archived"]
UnitLiteral = Literal["kg", "quintal", "ton", "liter", "dozen", "bundle", "piece"]


class ProductCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str
    name_en: str
    name_kn: Optional[str] = None
    name_hi: Optional[str] = None


class FarmerProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    farm_name: Optional[str] = None
    village: Optional[str] = None
    taluk: Optional[str] = None
    district: Optional[str] = None
    pincode: Optional[str] = None
    bio: Optional[str] = None


class FarmerProfileUpdate(BaseModel):
    farm_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    village: Optional[str] = Field(default=None, max_length=120)
    taluk: Optional[str] = Field(default=None, max_length=120)
    district: Optional[str] = Field(default=None, max_length=100)
    pincode: Optional[str] = Field(default=None, max_length=10)
    bio: Optional[str] = Field(default=None, max_length=1000)


class FarmerListingCreate(BaseModel):
    category_id: str
    product_name: str = Field(min_length=2, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    photo_urls: List[str] = Field(default_factory=list, max_length=6)
    available_quantity: float = Field(ge=0)
    unit: UnitLiteral = "kg"
    asking_price: float = Field(gt=0)
    quality_grade: QualityGradeLiteral = "standard"
    harvest_date: Optional[date] = None
    availability_date: Optional[date] = None
    farm_location: str = Field(min_length=2, max_length=200)
    pickup_location: str = Field(min_length=2, max_length=200)


class FarmerListingUpdate(BaseModel):
    product_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    photo_urls: Optional[List[str]] = Field(default=None, max_length=6)
    available_quantity: Optional[float] = Field(default=None, ge=0)
    unit: Optional[UnitLiteral] = None
    asking_price: Optional[float] = Field(default=None, gt=0)
    quality_grade: Optional[QualityGradeLiteral] = None
    harvest_date: Optional[date] = None
    availability_date: Optional[date] = None
    farm_location: Optional[str] = Field(default=None, min_length=2, max_length=200)
    pickup_location: Optional[str] = Field(default=None, min_length=2, max_length=200)
    listing_status: Optional[ListingStatusLiteral] = None


class FarmerListingOut(BaseModel):
    id: str
    farmer_id: str
    category_id: str
    category_slug: Optional[str] = None
    category_name: Optional[str] = None
    product_name: str
    description: Optional[str] = None
    photo_urls: List[str] = Field(default_factory=list)
    available_quantity: float
    reserved_quantity: float
    unit: str
    asking_price: float
    quality_grade: str
    harvest_date: Optional[date] = None
    availability_date: Optional[date] = None
    farm_location: str
    pickup_location: str
    verification_status: str
    listing_status: str
    created_at: datetime
    updated_at: datetime
