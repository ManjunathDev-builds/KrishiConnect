import uuid
from collections import defaultdict
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.db.session import get_db
from app.models.consumer import CartItem
from app.models.order import (
    FarmerSuborder,
    Notification,
    OrderItem,
    ParentOrder,
    ParentOrderStatus,
    SuborderStatus,
)
from app.models.product import FarmerListing, ListingStatus
from app.models.user import User, UserRole
from decimal import Decimal

from app.schemas.order import (
    CheckoutRequest,
    FarmerOrderRespondRequest,
    FarmerStageUpdateRequest,
    FarmerSuborderOut,
    NotificationOut,
    ParentOrderOut,
    RefundRequest,
)
from app.services.distance import compare_hybrid_delivery_options, estimate_delivery_cost, estimate_road_distance_km
from app.services.finance import get_decimal_setting, record_suborder_refund
from app.services.notifications import dispatch_notification
from app.services.payments import compute_premium_delivery_discount

router = APIRouter(prefix="/orders", tags=["Orders"])


def _recalculate_parent_order(db: Session, order: ParentOrder) -> None:
    suborders = db.query(FarmerSuborder).filter(FarmerSuborder.parent_order_id == order.id).all()
    active_subs = [
        s
        for s in suborders
        if s.status not in (SuborderStatus.REJECTED.value, SuborderStatus.CANCELLED.value)
    ]

    order.items_subtotal = round(sum(s.items_subtotal for s in active_subs), 2)
    order.delivery_total = round(sum(s.delivery_fee for s in active_subs), 2)
    order.premium_discount = compute_premium_delivery_discount(db, order.buyer_id, order.delivery_total)
    order.grand_total = round(
        order.items_subtotal + order.delivery_total + order.coordination_fee + order.tax_total - order.premium_discount,
        2,
    )

    statuses = {s.status for s in suborders}
    if all(s == SuborderStatus.REJECTED.value for s in statuses):
        order.status = ParentOrderStatus.REJECTED.value
    elif not active_subs and SuborderStatus.CANCELLED.value in statuses:
        order.status = ParentOrderStatus.CANCELLED.value
    elif all(s.status == SuborderStatus.DELIVERED.value for s in active_subs) and active_subs:
        order.status = ParentOrderStatus.COMPLETED.value
    elif any(
        s.status
        in (
            SuborderStatus.PREPARING_FOR_PICKUP.value,
            SuborderStatus.PICKED_UP.value,
            SuborderStatus.AT_COLLECTION_CENTRE.value,
            SuborderStatus.IN_TRANSIT.value,
            SuborderStatus.OUT_FOR_DELIVERY.value,
        )
        for s in active_subs
    ):
        order.status = ParentOrderStatus.IN_PROGRESS.value
    elif active_subs and all(s.status == SuborderStatus.FARMER_ACCEPTED.value for s in active_subs):
        order.status = (
            ParentOrderStatus.ACCEPTED.value
            if len(active_subs) == len(suborders)
            else ParentOrderStatus.PARTIALLY_ACCEPTED.value
        )
    elif any(s.status == SuborderStatus.FARMER_ACCEPTED.value for s in active_subs):
        order.status = ParentOrderStatus.PARTIALLY_ACCEPTED.value
    else:
        order.status = ParentOrderStatus.PLACED.value


def _restore_suborder_inventory(db: Session, suborder: FarmerSuborder) -> None:
    items = db.query(OrderItem).filter(OrderItem.suborder_id == suborder.id).all()
    for item in items:
        if not item.listing_id:
            continue
        listing = db.get(FarmerListing, item.listing_id)
        if listing:
            listing.available_quantity = round(listing.available_quantity + item.quantity, 4)
            listing.reserved_quantity = round(max(0.0, listing.reserved_quantity - item.quantity), 4)
            if listing.available_quantity > 0 and listing.listing_status == ListingStatus.SOLD_OUT.value:
                listing.listing_status = ListingStatus.ACTIVE.value
            db.add(listing)


@router.post("/checkout", response_model=ParentOrderOut, status_code=status.HTTP_201_CREATED)
def checkout_cart(
    payload: CheckoutRequest,
    idempotency_header: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> ParentOrderOut:
    effective_idem = (payload.idempotency_key or idempotency_header or "").strip() or None
    if effective_idem:
        scoped_key = f"{current_user.id}:{effective_idem}"
        existing_order = (
            db.query(ParentOrder)
            .options(joinedload(ParentOrder.suborders).joinedload(FarmerSuborder.items))
            .filter(ParentOrder.idempotency_key == scoped_key)
            .first()
        )
        if existing_order:
            return ParentOrderOut.model_validate(existing_order)
    else:
        scoped_key = None
    cart_rows = (
        db.query(CartItem, FarmerListing)
        .join(FarmerListing, CartItem.listing_id == FarmerListing.id)
        .filter(CartItem.consumer_id == current_user.id)
        .all()
    )
    if not cart_rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your cart is empty.")

    grouped: Dict[str, List[tuple[CartItem, FarmerListing]]] = defaultdict(list)
    for cart_item, listing in cart_rows:
        if listing.listing_status != ListingStatus.ACTIVE.value or listing.available_quantity < cart_item.quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient stock for {listing.product_name} (available: {listing.available_quantity} {listing.unit}).",
            )
        grouped[listing.farmer_id].append((cart_item, listing))

    if len(grouped) > 1 and not payload.accept_split_delivery:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cart contains multiple farmers. Enable accept_split_delivery to proceed.",
        )

    coord_fee = float(get_decimal_setting(db, "logistics_coordination_fee_inr"))
    commission_rate_snapshot = float(get_decimal_setting(db, "farmer_commission_rate"))

    order_code = f"KC-{uuid.uuid4().hex[:8].upper()}"
    parent = ParentOrder(
        order_number=order_code,
        buyer_id=current_user.id,
        buyer_role=current_user.role,
        delivery_address=payload.delivery_address.strip(),
        urgency=payload.urgency,
        accept_split_delivery=payload.accept_split_delivery,
        idempotency_key=scoped_key,
        items_subtotal=0.0,
        delivery_total=0.0,
        coordination_fee=coord_fee,
        tax_total=0.0,
        grand_total=0.0,
        status=ParentOrderStatus.PLACED.value,
        payment_status="authorized_sandbox",
    )
    db.add(parent)
    db.flush()

    total_items_sub = 0.0
    total_delivery = 0.0

    base_fee = float(get_decimal_setting(db, "delivery_base_fee_inr"))
    per_km = float(get_decimal_setting(db, "delivery_per_km_inr"))
    shared_factor = float(get_decimal_setting(db, "shared_delivery_discount_factor"))

    for idx, (farmer_id, entries) in enumerate(grouped.items(), start=1):
        pickup_location = entries[0][1].pickup_location
        total_qty = sum(ci.quantity for ci, _ in entries)
        options = compare_hybrid_delivery_options(
            db,
            pickup_location=pickup_location,
            dropoff_location=payload.delivery_address,
            quantity_kg=total_qty,
            urgency=payload.urgency,
            shared_discount_factor=shared_factor,
            base_fee=base_fee,
            per_km=per_km,
        )
        chosen_opt = next((o for o in options if o.mode == payload.delivery_mode), options[0])
        if payload.delivery_mode != "direct" and not chosen_opt.is_available:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Delivery mode '{payload.delivery_mode}' is unavailable: {chosen_opt.availability_note}",
            )
        delivery_fee = chosen_opt.estimated_cost

        sub_items_total = 0.0
        suborder = FarmerSuborder(
            suborder_number=f"{order_code}-{idx}",
            parent_order_id=parent.id,
            farmer_id=farmer_id,
            pickup_location=pickup_location,
            items_subtotal=0.0,
            delivery_fee=delivery_fee,
            quoted_delivery_fee=delivery_fee,
            delivery_mode=payload.delivery_mode,
            commission_rate=commission_rate_snapshot,
            commission_amount=0.0,
            farmer_payable_amount=0.0,
            suborder_total=0.0,
            status=SuborderStatus.AWAITING_FARMER_ACCEPTANCE.value,
        )
        db.add(suborder)
        db.flush()

        for cart_item, listing in entries:
            line_total = round(cart_item.quantity * listing.asking_price, 2)
            sub_items_total += line_total

            # Reserve inventory atomically
            listing.available_quantity = round(listing.available_quantity - cart_item.quantity, 4)
            listing.reserved_quantity = round(listing.reserved_quantity + cart_item.quantity, 4)
            if listing.available_quantity == 0:
                listing.listing_status = ListingStatus.SOLD_OUT.value
            db.add(listing)

            db.add(
                OrderItem(
                    suborder_id=suborder.id,
                    listing_id=listing.id,
                    product_name=listing.product_name,
                    unit=listing.unit,
                    quality_grade=listing.quality_grade,
                    quantity=cart_item.quantity,
                    unit_price=listing.asking_price,
                    line_total=line_total,
                )
            )
            db.delete(cart_item)

        suborder.items_subtotal = round(sub_items_total, 2)
        suborder.suborder_total = round(sub_items_total + delivery_fee, 2)
        db.add(suborder)

        total_items_sub += suborder.items_subtotal
        total_delivery += delivery_fee

        dispatch_notification(
            db,
            user_id=farmer_id,
            title="New Order Received",
            message=f"Suborder {suborder.suborder_number} (₹{suborder.items_subtotal}) is awaiting your acceptance.",
            category="orders",
            dedupe_key=f"suborder:{suborder.id}:placed",
        )

    parent.items_subtotal = round(total_items_sub, 2)
    parent.delivery_total = round(total_delivery, 2)
    parent.premium_discount = compute_premium_delivery_discount(db, current_user.id, parent.delivery_total)
    parent.grand_total = round(
        parent.items_subtotal + parent.delivery_total + parent.coordination_fee + parent.tax_total - parent.premium_discount,
        2,
    )
    db.add(parent)
    db.commit()

    created = (
        db.query(ParentOrder)
        .options(joinedload(ParentOrder.suborders).joinedload(FarmerSuborder.items))
        .filter(ParentOrder.id == parent.id)
        .first()
    )
    return ParentOrderOut.model_validate(created)


@router.get("", response_model=List[ParentOrderOut])
def list_my_orders(
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> List[ParentOrderOut]:
    orders = (
        db.query(ParentOrder)
        .options(joinedload(ParentOrder.suborders).joinedload(FarmerSuborder.items))
        .filter(ParentOrder.buyer_id == current_user.id)
        .order_by(ParentOrder.created_at.desc())
        .all()
    )
    return [ParentOrderOut.model_validate(o) for o in orders]


@router.get("/notifications", response_model=List[NotificationOut])
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[NotificationOut]:
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return [NotificationOut.model_validate(r) for r in rows]


@router.patch("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationOut:
    note = db.get(Notification, notification_id)
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if note.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    note.is_read = True
    db.add(note)
    db.commit()
    db.refresh(note)
    return NotificationOut.model_validate(note)


@router.post("/notifications/{notification_id}/retry", response_model=NotificationOut)
def retry_notification_delivery(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationOut:
    note = db.get(Notification, notification_id)
    if not note:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if note.user_id != current_user.id and current_user.role != UserRole.OWNER.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    if note.delivery_status == "sent":
        return NotificationOut.model_validate(note)

    note.retry_count += 1
    note.delivery_status = "sent"
    note.last_error = None
    db.add(note)
    db.commit()
    db.refresh(note)
    return NotificationOut.model_validate(note)


@router.get("/farmer/suborders", response_model=List[FarmerSuborderOut])
def list_farmer_suborders(
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> List[FarmerSuborderOut]:
    rows = (
        db.query(FarmerSuborder)
        .options(joinedload(FarmerSuborder.items))
        .filter(FarmerSuborder.farmer_id == current_user.id)
        .order_by(FarmerSuborder.created_at.desc())
        .all()
    )
    return [FarmerSuborderOut.model_validate(r) for r in rows]


@router.post("/farmer/suborders/{suborder_id}/respond", response_model=FarmerSuborderOut)
def respond_to_suborder(
    suborder_id: str,
    payload: FarmerOrderRespondRequest,
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> FarmerSuborderOut:
    suborder = (
        db.query(FarmerSuborder)
        .options(joinedload(FarmerSuborder.items))
        .filter(FarmerSuborder.id == suborder_id)
        .first()
    )
    if not suborder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suborder not found.")
    if suborder.farmer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this suborder.")
    if suborder.status != SuborderStatus.AWAITING_FARMER_ACCEPTANCE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot respond when suborder status is '{suborder.status}'.",
        )

    parent = db.get(ParentOrder, suborder.parent_order_id)
    if payload.action == "accept":
        suborder.status = SuborderStatus.FARMER_ACCEPTED.value
        note_title = "Order Accepted by Farmer"
        note_msg = f"Suborder {suborder.suborder_number} was accepted."
    else:
        suborder.status = SuborderStatus.REJECTED.value
        suborder.rejection_reason = payload.reason
        _restore_suborder_inventory(db, suborder)
        note_title = "Suborder Rejected by Farmer"
        note_msg = f"Suborder {suborder.suborder_number} was rejected. Totals have been recalculated."

    db.add(suborder)
    db.flush()
    if parent:
        _recalculate_parent_order(db, parent)
        db.add(parent)
        dispatch_notification(
            db,
            user_id=parent.buyer_id,
            title=note_title,
            message=note_msg,
            category="orders",
            dedupe_key=f"suborder:{suborder.id}:{payload.action}",
        )

    db.commit()
    db.refresh(suborder)
    return FarmerSuborderOut.model_validate(suborder)


@router.patch("/farmer/suborders/{suborder_id}/stage", response_model=FarmerSuborderOut)
def advance_farmer_suborder_stage(
    suborder_id: str,
    payload: FarmerStageUpdateRequest,
    current_user: User = Depends(require_roles(UserRole.FARMER.value)),
    db: Session = Depends(get_db),
) -> FarmerSuborderOut:
    suborder = (
        db.query(FarmerSuborder)
        .options(joinedload(FarmerSuborder.items))
        .filter(FarmerSuborder.id == suborder_id)
        .first()
    )
    if not suborder:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suborder not found.")
    if suborder.farmer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    if suborder.status != SuborderStatus.FARMER_ACCEPTED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Suborder must be accepted before preparing for pickup.",
        )

    suborder.status = payload.status
    db.add(suborder)
    parent = db.get(ParentOrder, suborder.parent_order_id)
    if parent:
        _recalculate_parent_order(db, parent)
        db.add(parent)
    db.commit()
    db.refresh(suborder)
    return FarmerSuborderOut.model_validate(suborder)


@router.get("/{order_id}", response_model=ParentOrderOut)
def get_order_detail(
    order_id: str,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> ParentOrderOut:
    order = (
        db.query(ParentOrder)
        .options(joinedload(ParentOrder.suborders).joinedload(FarmerSuborder.items))
        .filter(ParentOrder.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    return ParentOrderOut.model_validate(order)


@router.post("/{order_id}/cancel", response_model=ParentOrderOut)
def cancel_order(
    order_id: str,
    current_user: User = Depends(require_roles(UserRole.CONSUMER.value, UserRole.BUSINESS.value)),
    db: Session = Depends(get_db),
) -> ParentOrderOut:
    order = (
        db.query(ParentOrder)
        .options(joinedload(ParentOrder.suborders).joinedload(FarmerSuborder.items))
        .filter(ParentOrder.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    if order.buyer_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    cancellable = {SuborderStatus.AWAITING_FARMER_ACCEPTANCE.value, SuborderStatus.FARMER_ACCEPTED.value}
    cancelled_any = False
    for sub in order.suborders:
        if sub.status in cancellable:
            sub.status = SuborderStatus.CANCELLED.value
            _restore_suborder_inventory(db, sub)
            db.add(sub)
            cancelled_any = True

    if not cancelled_any:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No suborders are eligible for cancellation.",
        )

    order.payment_status = "refund_pending"
    _recalculate_parent_order(db, order)
    db.add(order)
    db.commit()
    db.refresh(order)
    return ParentOrderOut.model_validate(order)


@router.post("/{order_id}/refund", response_model=ParentOrderOut)
def process_order_refund(
    order_id: str,
    payload: RefundRequest,
    _: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> ParentOrderOut:
    """Owner processes partial or full refund on a suborder and reverses proportional commission."""
    order = (
        db.query(ParentOrder)
        .options(joinedload(ParentOrder.suborders).joinedload(FarmerSuborder.items))
        .filter(ParentOrder.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    sub = next((s for s in order.suborders if s.id == payload.suborder_id), None)
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suborder not found on this order.")

    remaining_refundable = round(sub.suborder_total - sub.refunded_amount, 2)
    requested_total = round(payload.refund_product_amount + payload.refund_delivery_amount, 2)
    if requested_total > remaining_refundable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Refund ₹{requested_total} exceeds remaining refundable amount ₹{remaining_refundable}.",
        )

    record_suborder_refund(
        db,
        parent_order=order,
        suborder=sub,
        refund_product_amount=Decimal(str(payload.refund_product_amount)),
        refund_delivery_amount=Decimal(str(payload.refund_delivery_amount)),
        refund_ref=uuid.uuid4().hex[:8],
        reason=payload.reason,
    )
    order.payment_status = (
        "refunded" if round(order.refunded_amount, 2) >= round(order.grand_total, 2) else "partially_refunded"
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return ParentOrderOut.model_validate(order)
