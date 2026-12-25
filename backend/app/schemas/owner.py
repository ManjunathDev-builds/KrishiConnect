from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


AccountStatusLiteral = Literal["active", "pending_verification", "suspended"]
TicketStatusLiteral = Literal["open", "in_progress", "in_review", "waiting_for_user", "resolved", "closed"]


class OwnerUserStatusUpdate(BaseModel):
    status: AccountStatusLiteral
    is_verified: Optional[bool] = None
    reason: Optional[str] = Field(default=None, max_length=300)


class PlatformSettingUpdate(BaseModel):
    value: str = Field(min_length=1, max_length=2000)
    description: Optional[str] = Field(default=None, max_length=255)


class PlatformSettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    value: str
    description: Optional[str] = None
    updated_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_id: Optional[str] = None
    action: str
    target_type: str
    target_id: Optional[str] = None
    details: Optional[str] = None
    created_at: datetime


class PlatformOverviewOut(BaseModel):
    total_users: int
    farmers_count: int
    consumers_count: int
    businesses_count: int
    logistics_count: int
    owners_count: int
    active_listings_count: int = 0
    total_orders_count: int = 0
    gmv_inr: float = 0.0
    active_deliveries_count: int = 0
    pending_farmtrust_count: int = 0


class CategoryCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=50, pattern="^[a-z0-9_-]+$")
    name_en: str = Field(min_length=2, max_length=80)
    name_kn: Optional[str] = Field(default=None, max_length=120)
    name_hi: Optional[str] = Field(default=None, max_length=120)


class SupportTicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    order_id: Optional[str] = None
    category: str = "general"
    priority: str = "medium"
    subject: str
    description: str
    attachment_url: Optional[str] = None
    status: str
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = None
    created_at: datetime


class SupportTicketUpdate(BaseModel):
    status: TicketStatusLiteral
    assigned_to: Optional[str] = None
    resolution_notes: Optional[str] = Field(default=None, max_length=1000)
