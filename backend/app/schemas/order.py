from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


UrgencyLiteral = Literal["standard", "express", "flexible"]
DeliveryModeLiteral = Literal["direct", "shared", "collection_centre", "regional_hub"]


class CheckoutRequest(BaseModel):
    delivery_address: str = Field(min_length=3, max_length=300)
    urgency: UrgencyLiteral = "standard"
    delivery_mode: DeliveryModeLiteral = "direct"
    accept_split_delivery: bool = True
    idempotency_key: Optional[str] = Field(default=None, max_length=120)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    listing_id: Optional[str] = None
    product_name: str
    unit: str
    quality_grade: str
    quantity: float
    unit_price: float
    line_total: float


class FarmerSuborderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    suborder_number: str
    parent_order_id: str
    farmer_id: str
    pickup_location: str
    items_subtotal: float
    delivery_fee: float
    quoted_delivery_fee: float = 0.0
    delivery_mode: str = "direct"
    commission_rate: float = 0.03
    commission_amount: float = 0.0
    farmer_payable_amount: float = 0.0
    refunded_amount: float = 0.0
    suborder_total: float
    status: str
    rejection_reason: Optional[str] = None
    created_at: datetime
    items: List[OrderItemOut] = Field(default_factory=list)


class ParentOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_number: str
    buyer_id: str
    buyer_role: str
    delivery_address: str
    urgency: str
    accept_split_delivery: bool
    items_subtotal: float
    delivery_total: float
    coordination_fee: float = 0.0
    tax_total: float = 0.0
    premium_discount: float = 0.0
    grand_total: float
    refunded_amount: float = 0.0
    status: str
    payment_status: str
    created_at: datetime
    suborders: List[FarmerSuborderOut] = Field(default_factory=list)


class FarmerOrderRespondRequest(BaseModel):
    action: Literal["accept", "reject"]
    reason: Optional[str] = Field(default=None, max_length=300)


class FarmerStageUpdateRequest(BaseModel):
    status: Literal["preparing_for_pickup"]


class RefundRequest(BaseModel):
    suborder_id: str
    refund_product_amount: float = Field(gt=0)
    refund_delivery_amount: float = Field(default=0.0, ge=0)
    reason: Optional[str] = Field(default=None, max_length=300)


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    message: str
    is_read: bool
    delivery_status: str = "sent"
    retry_count: int = 0
    last_error: Optional[str] = None
    created_at: datetime
