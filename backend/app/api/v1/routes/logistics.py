from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.api.v1.routes.orders import _recalculate_parent_order
from app.db.seed import seed_default_centres
from app.db.session import get_db
from app.models.logistics import CollectionCentre, Delivery, DeliveryMode, Vehicle
from app.models.order import FarmerSuborder, Notification, ParentOrder, SuborderStatus
from app.models.user import User, UserRole
from app.schemas.logistics import (
    AvailableDeliveryJobOut,
    ClaimDeliveryRequest,
    CollectionCentreCreate,
    CollectionCentreOut,
    DeliveryOut,
    DeliveryStageUpdate,
    VehicleCreate,
    VehicleOut,
)
from pydantic import BaseModel, Field

from app.services.distance import (
    DeliveryOptionQuote,
    compare_hybrid_delivery_options,
    estimate_road_distance_km,
)
from app.services.finance import get_decimal_setting, settle_suborder_completion

router = APIRouter(prefix="/logistics", tags=["Logistics"])


class DeliveryQuoteRequest(BaseModel):
    pickup_location: str = Field(min_length=2, max_length=200)
    dropoff_location: str = Field(min_length=2, max_length=300)
    quantity_kg: float = Field(gt=0)
    urgency: str = "standard"


@router.post("/quote-delivery", response_model=List[DeliveryOptionQuote])
def quote_hybrid_delivery(
    payload: DeliveryQuoteRequest,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[DeliveryOptionQuote]:
    return compare_hybrid_delivery_options(
        db,
        pickup_location=payload.pickup_location,
        dropoff_location=payload.dropoff_location,
        quantity_kg=payload.quantity_kg,
        urgency=payload.urgency,
        coordination_fee=float(get_decimal_setting(db, "logistics_coordination_fee_inr")),
        shared_discount_factor=float(get_decimal_setting(db, "shared_delivery_discount_factor")),
        base_fee=float(get_decimal_setting(db, "delivery_base_fee_inr")),
        per_km=float(get_decimal_setting(db, "delivery_per_km_inr")),
    )


@router.get("/centres", response_model=List[CollectionCentreOut])
def list_collection_centres(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[CollectionCentreOut]:
    seed_default_centres(db)
    rows = db.query(CollectionCentre).order_by(CollectionCentre.district.asc()).all()
    return [CollectionCentreOut.model_validate(r) for r in rows]


@router.post("/centres", response_model=CollectionCentreOut, status_code=status.HTTP_201_CREATED)
def create_collection_centre(
    payload: CollectionCentreCreate,
    _: User = Depends(require_roles(UserRole.OWNER.value)),
    db: Session = Depends(get_db),
) -> CollectionCentreOut:
    centre = CollectionCentre(**payload.model_dump())
    db.add(centre)
    db.commit()
    db.refresh(centre)
    return CollectionCentreOut.model_validate(centre)


@router.get("/vehicles", response_model=List[VehicleOut])
def list_my_vehicles(
    current_user: User = Depends(require_roles(UserRole.LOGISTICS.value)),
    db: Session = Depends(get_db),
) -> List[VehicleOut]:
    rows = db.query(Vehicle).filter(Vehicle.partner_id == current_user.id).all()
    return [VehicleOut.model_validate(r) for r in rows]


@router.post("/vehicles", response_model=VehicleOut, status_code=status.HTTP_201_CREATED)
def register_vehicle(
    payload: VehicleCreate,
    current_user: User = Depends(require_roles(UserRole.LOGISTICS.value)),
    db: Session = Depends(get_db),
) -> VehicleOut:
    vehicle = Vehicle(
        partner_id=current_user.id,
        vehicle_type=payload.vehicle_type,
        registration_number=payload.registration_number.strip().upper(),
        capacity_kg=payload.capacity_kg,
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return VehicleOut.model_validate(vehicle)


@router.get("/available-jobs", response_model=List[AvailableDeliveryJobOut])
def list_available_jobs(
    _: User = Depends(require_roles(UserRole.LOGISTICS.value)),
    db: Session = Depends(get_db),
) -> List[AvailableDeliveryJobOut]:
    assigned_sub_ids = {row[0] for row in db.query(Delivery.suborder_id).all()}
    eligible_statuses = [
        SuborderStatus.FARMER_ACCEPTED.value,
        SuborderStatus.PREPARING_FOR_PICKUP.value,
    ]
    rows = (
        db.query(FarmerSuborder, ParentOrder)
        .join(ParentOrder, FarmerSuborder.parent_order_id == ParentOrder.id)
        .filter(FarmerSuborder.status.in_(eligible_statuses))
        .order_by(FarmerSuborder.created_at.asc())
        .all()
    )

    jobs: List[AvailableDeliveryJobOut] = []
    for sub, parent in rows:
        if sub.id in assigned_sub_ids:
            continue
        dist_km = estimate_road_distance_km(sub.pickup_location, parent.delivery_address)
        rec_mode = DeliveryMode.COLLECTION_CENTRE.value if dist_km > 40 else DeliveryMode.DIRECT.value
        earnings = round(sub.delivery_fee * 0.85, 2)
        jobs.append(
            AvailableDeliveryJobOut(
                suborder_id=sub.id,
                suborder_number=sub.suborder_number,
                pickup_location=sub.pickup_location,
                dropoff_location=parent.delivery_address,
                estimated_distance_km=dist_km,
                recommended_mode=rec_mode,
                estimated_earnings=earnings,
                suborder_status=sub.status,
            )
        )
    return jobs


@router.post("/jobs/{suborder_id}/claim", response_model=DeliveryOut, status_code=status.HTTP_201_CREATED)
def claim_delivery_job(
    suborder_id: str,
    payload: ClaimDeliveryRequest,
    current_user: User = Depends(require_roles(UserRole.LOGISTICS.value)),
    db: Session = Depends(get_db),
) -> DeliveryOut:
    sub = db.get(FarmerSuborder, suborder_id)
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suborder not found.")
    if sub.status not in (
        SuborderStatus.FARMER_ACCEPTED.value,
        SuborderStatus.PREPARING_FOR_PICKUP.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Suborder is not ready for logistics assignment.",
        )

    if db.query(Delivery).filter(Delivery.suborder_id == sub.id).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Delivery job already claimed.")

    if payload.vehicle_id:
        vehicle = db.get(Vehicle, payload.vehicle_id)
        if not vehicle or vehicle.partner_id != current_user.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid vehicle.")

    if payload.collection_centre_id:
        centre = db.get(CollectionCentre, payload.collection_centre_id)
        if not centre:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Collection centre not found.")

    parent = db.get(ParentOrder, sub.parent_order_id)
    dropoff = parent.delivery_address if parent else "Customer Address"
    dist_km = estimate_road_distance_km(sub.pickup_location, dropoff)
    mode = payload.delivery_mode or (
        DeliveryMode.COLLECTION_CENTRE.value if dist_km > 40 else DeliveryMode.DIRECT.value
    )

    delivery = Delivery(
        suborder_id=sub.id,
        partner_id=current_user.id,
        vehicle_id=payload.vehicle_id,
        collection_centre_id=payload.collection_centre_id,
        delivery_mode=mode,
        pickup_location=sub.pickup_location,
        dropoff_location=dropoff,
        estimated_distance_km=dist_km,
        estimated_cost=sub.delivery_fee,
        partner_earnings=round(sub.delivery_fee * 0.85, 2),
        stage="assigned",
    )
    db.add(delivery)
    db.commit()
    db.refresh(delivery)
    return DeliveryOut.model_validate(delivery)


@router.get("/my-deliveries", response_model=List[DeliveryOut])
def list_my_deliveries(
    current_user: User = Depends(require_roles(UserRole.LOGISTICS.value)),
    db: Session = Depends(get_db),
) -> List[DeliveryOut]:
    rows = (
        db.query(Delivery)
        .filter(Delivery.partner_id == current_user.id)
        .order_by(Delivery.created_at.desc())
        .all()
    )
    return [DeliveryOut.model_validate(r) for r in rows]


@router.patch("/deliveries/{delivery_id}/stage", response_model=DeliveryOut)
def update_delivery_stage(
    delivery_id: str,
    payload: DeliveryStageUpdate,
    current_user: User = Depends(require_roles(UserRole.LOGISTICS.value)),
    db: Session = Depends(get_db),
) -> DeliveryOut:
    delivery = db.get(Delivery, delivery_id)
    if not delivery:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found.")
    if delivery.partner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")

    delivery.stage = payload.stage
    if payload.stage == "picked_up" and payload.proof_note:
        delivery.pickup_proof_note = payload.proof_note
    elif payload.stage == "delivered" and payload.proof_note:
        delivery.delivery_proof_note = payload.proof_note

    sub = db.get(FarmerSuborder, delivery.suborder_id)
    if sub:
        sub.status = payload.stage
        db.add(sub)
        db.flush()
        parent = db.get(ParentOrder, sub.parent_order_id)
        if parent:
            _recalculate_parent_order(db, parent)
            db.add(parent)
            if payload.stage == "delivered":
                settle_suborder_completion(db, parent, sub)
                db.add(
                    Notification(
                        user_id=parent.buyer_id,
                        title="Order Delivered",
                        message=f"Suborder {sub.suborder_number} has been delivered.",
                    )
                )

    db.add(delivery)
    db.commit()
    db.refresh(delivery)
    return DeliveryOut.model_validate(delivery)
