"""Provider-abstracted route, distance & hybrid delivery cost estimation service.

Includes a BaseRouteProvider interface so Google Maps / OSRM can be plugged in later,
and a KarnatakaPilotRouteProvider fallback that clearly flags estimates.
"""
import math
from abc import ABC, abstractmethod
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.models.logistics import CollectionCentre, Vehicle

KARNATAKA_LOCATIONS: Dict[str, Tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "mandya": (12.5218, 76.8951),
    "srirangapatna": (12.4237, 76.6828),
    "mysuru": (12.2958, 76.6394),
    "mysore": (12.2958, 76.6394),
    "hassan": (13.0033, 76.1004),
    "tumakuru": (13.3379, 77.1173),
    "ramanagara": (12.7150, 77.2813),
    "chikkaballapur": (13.4355, 77.7315),
    "kolar": (13.1362, 78.1291),
    "shivamogga": (13.9299, 75.5681),
    "hubballi": (15.3647, 75.1240),
    "dharwad": (15.4589, 75.0078),
    "belagavi": (15.8497, 74.4977),
    "mangaluru": (12.9141, 74.8560),
    "davangere": (14.4644, 75.9218),
    "chitradurga": (14.2251, 76.3980),
}

DEFAULT_FALLBACK_DISTANCE_KM = 65.0
ROAD_TORTUOSITY_FACTOR = 1.25


class RouteEstimate(BaseModel):
    estimated_distance_km: float
    is_live_routing: bool
    routing_note: str


class DeliveryOptionQuote(BaseModel):
    mode: str
    label: str
    estimated_distance_km: float
    estimated_cost: float
    coordination_fee: float
    is_available: bool
    availability_note: str
    is_recommended: bool = False
    is_estimate: bool = True


class BaseRouteProvider(ABC):
    @abstractmethod
    def estimate_route(self, origin: Optional[str], destination: Optional[str]) -> RouteEstimate:
        ...


class KarnatakaPilotRouteProvider(BaseRouteProvider):
    def estimate_route(self, origin: Optional[str], destination: Optional[str]) -> RouteEstimate:
        dist = estimate_road_distance_km(origin, destination)
        return RouteEstimate(
            estimated_distance_km=dist,
            is_live_routing=False,
            routing_note="Estimated road distance using Karnataka pilot district coordinates (live routing API not configured).",
        )


def get_route_provider() -> BaseRouteProvider:
    return KarnatakaPilotRouteProvider()


def _find_coords(location_text: Optional[str]) -> Optional[Tuple[float, float]]:
    if not location_text:
        return None
    lower = location_text.lower()
    for name, coords in KARNATAKA_LOCATIONS.items():
        if name in lower:
            return coords
    return None


def estimate_road_distance_km(origin: Optional[str], destination: Optional[str]) -> float:
    """Estimate road distance in km (with 1.25x road tortuosity factor; never raw straight-line)."""
    if origin and destination and origin.strip().lower() == destination.strip().lower():
        return 8.0

    c1 = _find_coords(origin)
    c2 = _find_coords(destination)
    if not c1 or not c2:
        return DEFAULT_FALLBACK_DISTANCE_KM

    lat1, lon1 = map(math.radians, c1)
    lat2, lon2 = map(math.radians, c2)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    straight_km = 2 * 6371.0 * math.asin(math.sqrt(a))
    return round(max(5.0, straight_km * ROAD_TORTUOSITY_FACTOR), 1)


VEHICLE_TYPE_MULTIPLIER = {
    "two_wheeler": 0.85,
    "tempo": 1.0,
    "pickup_van": 1.05,
    "mini_truck": 1.1,
    "refrigerated_van": 1.25,
}


def estimate_delivery_cost(
    distance_km: float,
    quantity: float,
    urgency: str = "standard",
    *,
    base_fee: float = 25.0,
    per_km: float = 1.4,
    weight_surcharge_per_kg: float = 0.4,
    vehicle_type: Optional[str] = None,
    handling_fee: float = 0.0,
) -> float:
    """Estimate practical delivery cost in INR using road distance, load, vehicle type, and handling."""
    distance_charge = distance_km * per_km
    weight_surcharge = max(0.0, quantity - 10.0) * weight_surcharge_per_kg
    urgency_multiplier = {"flexible": 0.9, "standard": 1.0, "express": 1.35}.get(urgency, 1.0)
    vehicle_mult = VEHICLE_TYPE_MULTIPLIER.get(vehicle_type or "", 1.0)
    total = Decimal(str(((base_fee + distance_charge + weight_surcharge) * urgency_multiplier * vehicle_mult) + handling_fee))
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def allocate_shared_delivery_cost(
    total_trip_cost: float,
    participant_weights_kg: List[float],
    route_detour_factors: Optional[List[float]] = None,
) -> List[float]:
    """Allocate shared delivery cost fairly based on capacity/weight and route contribution."""
    if not participant_weights_kg:
        return []
    factors = route_detour_factors or [1.0] * len(participant_weights_kg)
    weighted = [max(0.1, w) * max(0.5, f) for w, f in zip(participant_weights_kg, factors)]
    total_weight = sum(weighted)
    trip_d = Decimal(str(total_trip_cost))

    allocations: List[Decimal] = []
    for i, w in enumerate(weighted):
        if i == len(weighted) - 1:
            # Ensure exact sum equals total_trip_cost
            allocations.append((trip_d - sum(allocations)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        else:
            share = (trip_d * Decimal(str(w)) / Decimal(str(total_weight))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            allocations.append(share)
    return [float(a) for a in allocations]


def compare_hybrid_delivery_options(
    db: Session,
    *,
    pickup_location: str,
    dropoff_location: str,
    quantity_kg: float,
    urgency: str = "standard",
    coordination_fee: float = 0.0,
    shared_discount_factor: float = 0.70,
    base_fee: float = 25.0,
    per_km: float = 1.4,
) -> List[DeliveryOptionQuote]:
    """Compare Direct, Shared/Batched, Village Collection Centre, and Regional Hub delivery."""
    route = get_route_provider().estimate_route(pickup_location, dropoff_location)
    dist = route.estimated_distance_km

    direct_cost = estimate_delivery_cost(dist, quantity_kg, urgency, base_fee=base_fee, per_km=per_km)
    shared_cost = float(
        (Decimal(str(direct_cost)) * Decimal(str(shared_discount_factor))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    )
    cc_cost = float(
        (Decimal(str(direct_cost)) * Decimal("0.80")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )
    hub_cost = float(
        (Decimal(str(direct_cost)) * Decimal("0.75")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )

    has_vehicle_capacity = (
        db.query(Vehicle).filter(Vehicle.is_active.is_(True), Vehicle.capacity_kg >= quantity_kg).count() > 0
    )
    has_cc = (
        db.query(CollectionCentre)
        .filter(
            CollectionCentre.operating_status == "active",
            CollectionCentre.is_regional_hub.is_(False),
            CollectionCentre.storage_capacity_kg >= quantity_kg,
        )
        .count()
        > 0
    )
    has_hub = (
        db.query(CollectionCentre)
        .filter(
            CollectionCentre.operating_status == "active",
            CollectionCentre.is_regional_hub.is_(True),
            CollectionCentre.storage_capacity_kg >= quantity_kg,
        )
        .count()
        > 0
    )

    options = [
        DeliveryOptionQuote(
            mode="direct",
            label="Direct Farm-to-Buyer Delivery",
            estimated_distance_km=dist,
            estimated_cost=direct_cost,
            coordination_fee=coordination_fee,
            is_available=True,
            availability_note=(
                "Active fleet capacity confirmed."
                if has_vehicle_capacity
                else "Pending partner pickup acceptance (no pre-assigned vehicle capacity verified yet)."
            ),
            is_recommended=(dist <= 35 or urgency == "express"),
            is_estimate=True,
        ),
        DeliveryOptionQuote(
            mode="shared",
            label="Shared / Batched Delivery",
            estimated_distance_km=round(dist * 1.1, 1),
            estimated_cost=shared_cost,
            coordination_fee=coordination_fee,
            is_available=(urgency != "express"),
            availability_note=(
                "Not available for express urgency."
                if urgency == "express"
                else "Cost allocated fairly by load weight and route share."
            ),
            is_recommended=(dist > 35 and urgency != "express"),
            is_estimate=True,
        ),
        DeliveryOptionQuote(
            mode="collection_centre",
            label="Village Collection Point",
            estimated_distance_km=dist,
            estimated_cost=cc_cost,
            coordination_fee=coordination_fee,
            is_available=has_cc,
            availability_note=(
                "Active Village Collection Centre available."
                if has_cc
                else "No active collection centre with required capacity."
            ),
            is_estimate=True,
        ),
        DeliveryOptionQuote(
            mode="regional_hub",
            label="Regional Distribution Hub",
            estimated_distance_km=dist,
            estimated_cost=hub_cost,
            coordination_fee=coordination_fee,
            is_available=has_hub,
            availability_note=(
                "Active Regional Hub available for bulk aggregation."
                if has_hub
                else "No active regional hub with required capacity."
            ),
            is_estimate=True,
        ),
    ]
    return options
