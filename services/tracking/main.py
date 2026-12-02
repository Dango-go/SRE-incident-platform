import os
import time
import uuid
import math
import logging
from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException
import uvicorn

logging.basicConfig(level=logging.INFO, format='{"timestamp": "%(asctime)s", "level": "%(levelname)s", "service": "tracking", "message": "%(message)s"}')
logger = logging.getLogger("tracking")

app = FastAPI(title="Tracking, Dispatch & ETA Service", version="1.1.0")
PORT = int(os.environ.get("PORT", "8008"))
START_TIME = time.time()

TRANSPORT_SPEEDS_KMH = {
    "PEDESTRIAN": 5.0,
    "BICYCLE": 16.0,
    "CAR": 35.0,
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate geodesic distance between two coordinates in kilometers."""
    earth_radius_km = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(earth_radius_km * c, 2)


class TransportType(str, Enum):
    PEDESTRIAN = "PEDESTRIAN"
    BICYCLE = "BICYCLE"
    CAR = "CAR"


class LocationUpdate(BaseModel):
    courier_id: str
    latitude: float
    longitude: float
    speed_kmh: Optional[float] = 15.0
    heading: Optional[float] = 90.0


class CourierStatusUpdate(BaseModel):
    is_available: bool


class LocationRecord(BaseModel):
    courier_id: str
    latitude: float
    longitude: float
    speed_kmh: float
    heading: float
    transport_type: TransportType
    max_range_km: float
    is_available: bool
    updated_at: int


class FindCourierRequest(BaseModel):
    order_id: str
    pickup_lat: float = 50.4474
    pickup_lon: float = 30.5222
    dropoff_lat: float = 50.4501
    dropoff_lon: float = 30.5234


class AssignCourierRequest(BaseModel):
    order_id: str
    courier_id: str


class Assignment(BaseModel):
    assignment_id: str
    order_id: str
    courier_id: str
    status: str
    assigned_at: int
    transport_type: Optional[str] = "BICYCLE"
    distance_to_pickup_km: Optional[float] = 1.2
    delivery_distance_km: Optional[float] = 2.5


class EstimateETARequest(BaseModel):
    restaurant_id: str
    distance_km: float = 3.0
    items_count: int = 2
    transport_type: Optional[str] = "BICYCLE"


class ETAResponse(BaseModel):
    prep_time_minutes: int
    delivery_time_minutes: int
    buffer_minutes: int
    total_eta_minutes: int
    transport_type: str
    estimated_delivery_timestamp: int


couriers_db: Dict[str, LocationRecord] = {
    "courier-01": LocationRecord(
        courier_id="courier-01",
        latitude=50.4501,
        longitude=30.5234,
        speed_kmh=5.0,
        heading=90.0,
        transport_type=TransportType.PEDESTRIAN,
        max_range_km=2.0,
        is_available=True,
        updated_at=int(time.time()),
    ),
    "courier-02": LocationRecord(
        courier_id="courier-02",
        latitude=50.4633,
        longitude=30.5186,
        speed_kmh=16.0,
        heading=180.0,
        transport_type=TransportType.BICYCLE,
        max_range_km=6.0,
        is_available=True,
        updated_at=int(time.time()),
    ),
    "courier-03": LocationRecord(
        courier_id="courier-03",
        latitude=50.4312,
        longitude=30.5450,
        speed_kmh=38.0,
        heading=270.0,
        transport_type=TransportType.CAR,
        max_range_km=25.0,
        is_available=True,
        updated_at=int(time.time()),
    ),
}

assignments_by_order: Dict[str, Assignment] = {}
assignments_by_id: Dict[str, Assignment] = {}


@app.get("/healthz")
def liveness():
    return {"status": "SERVING", "service": "tracking", "uptime_seconds": int(time.time() - START_TIME)}


@app.get("/readyz")
def readiness():
    return {"status": "READY", "service": "tracking"}


# Geo-Tracking Endpoints
@app.post("/api/v1/geo/location", response_model=LocationRecord)
def update_location(loc: LocationUpdate):
    rec = couriers_db.get(loc.courier_id)
    now = int(time.time())
    if rec:
        rec.latitude = loc.latitude
        rec.longitude = loc.longitude
        rec.speed_kmh = loc.speed_kmh or rec.speed_kmh
        rec.heading = loc.heading or rec.heading
        rec.updated_at = now
    else:
        rec = LocationRecord(
            courier_id=loc.courier_id,
            latitude=loc.latitude,
            longitude=loc.longitude,
            speed_kmh=loc.speed_kmh or 15.0,
            heading=loc.heading or 0.0,
            transport_type=TransportType.BICYCLE,
            max_range_km=5.0,
            is_available=True,
            updated_at=now,
        )
        couriers_db[loc.courier_id] = rec
    return rec


@app.get("/api/v1/geo/location/{courier_id}", response_model=LocationRecord)
def get_location(courier_id: str):
    rec = couriers_db.get(courier_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Courier location not found")
    return rec


@app.get("/api/v1/geo/couriers/available", response_model=List[LocationRecord])
def get_available_couriers():
    return [c for c in couriers_db.values() if c.is_available]


@app.put("/api/v1/geo/couriers/{courier_id}/status", response_model=LocationRecord)
def update_courier_status(courier_id: str, status_update: CourierStatusUpdate):
    rec = couriers_db.get(courier_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Courier not found")
    rec.is_available = status_update.is_available
    rec.updated_at = int(time.time())
    logger.info(f"Courier {courier_id} availability changed to {status_update.is_available}")
    return rec


# Dispatch Endpoints
@app.post("/api/v1/dispatch/find")
def find_courier(req: FindCourierRequest):
    delivery_dist = haversine_km(req.pickup_lat, req.pickup_lon, req.dropoff_lat, req.dropoff_lon)
    logger.info(f"Finding courier for order {req.order_id}: delivery distance is {delivery_dist} km")

    available = [c for c in couriers_db.values() if c.is_available]
    available_ids = [c.courier_id for c in available]
    candidates = []

    for c in available:
        if c.max_range_km >= delivery_dist:
            dist_to_pickup = haversine_km(c.latitude, c.longitude, req.pickup_lat, req.pickup_lon)
            candidates.append({
                "courier_id": c.courier_id,
                "dist_to_pickup": dist_to_pickup,
                "transport_type": c.transport_type.value,
            })

    if not candidates:
        fallback_id = available_ids[0] if available_ids else "courier-01"
        return {
            "order_id": req.order_id,
            "delivery_distance_km": delivery_dist,
            "available_couriers": available_ids or ["courier-01", "courier-02", "courier-03"],
            "best_courier_id": fallback_id,
            "transport_type": "BICYCLE",
            "distance_to_pickup_km": 1.5,
        }

    candidates.sort(key=lambda x: x["dist_to_pickup"])
    best = candidates[0]
    logger.info(f"Selected best courier {best['courier_id']} ({best['transport_type']}) at {best['dist_to_pickup']} km")

    return {
        "order_id": req.order_id,
        "delivery_distance_km": delivery_dist,
        "available_couriers": available_ids,
        "best_courier_id": best["courier_id"],
        "transport_type": best["transport_type"],
        "distance_to_pickup_km": best["dist_to_pickup"],
    }


@app.post("/api/v1/dispatch/assign", response_model=Assignment)
def assign_courier(req: AssignCourierRequest):
    now = int(time.time())
    asgn = Assignment(
        assignment_id=f"asgn-{uuid.uuid4().hex[:8]}",
        order_id=req.order_id,
        courier_id=req.courier_id,
        status="ASSIGNED",
        assigned_at=now,
    )
    assignments_by_order[req.order_id] = asgn
    assignments_by_id[asgn.assignment_id] = asgn

    if req.courier_id in couriers_db:
        couriers_db[req.courier_id].is_available = False
        couriers_db[req.courier_id].updated_at = now

    logger.info(f"Assigned courier {asgn.courier_id} to order {asgn.order_id}")
    return asgn


@app.post("/api/v1/dispatch/assignments/{assignment_id}/accept", response_model=Assignment)
def accept_assignment(assignment_id: str):
    asgn = assignments_by_id.get(assignment_id)
    if not asgn:
        raise HTTPException(status_code=404, detail="Assignment not found")
    asgn.status = "ACCEPTED"
    logger.info(f"Assignment {assignment_id} accepted")
    return asgn


@app.get("/api/v1/dispatch/assignments/{order_id}", response_model=Assignment)
def get_assignment(order_id: str):
    asgn = assignments_by_order.get(order_id)
    if not asgn:
        raise HTTPException(status_code=404, detail="No assignment for this order")
    return asgn


# ETA Endpoints
@app.post("/api/v1/eta/estimate", response_model=ETAResponse)
def estimate_eta(req: EstimateETARequest):
    dist = max(req.distance_km, 0.5)
    cnt = max(req.items_count, 1)
    transport = (req.transport_type or "BICYCLE").upper()
    speed = TRANSPORT_SPEEDS_KMH.get(transport, 16.0)

    prep_time = 10 + (cnt * 2)
    travel_time = max(int((dist / speed) * 60), 2)
    buffer_time = 4
    total = prep_time + travel_time + buffer_time
    now = int(time.time())

    logger.info(f"ETA calculated: dist={dist}km ({transport}), prep={prep_time}m, travel={travel_time}m, total={total}m")
    return ETAResponse(
        prep_time_minutes=prep_time,
        delivery_time_minutes=travel_time,
        buffer_minutes=buffer_time,
        total_eta_minutes=total,
        transport_type=transport,
        estimated_delivery_timestamp=now + (total * 60),
    )


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
