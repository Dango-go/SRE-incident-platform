import os
import sys
import time
import uuid
import asyncio
from typing import Dict, List, Optional
from contextlib import asynccontextmanager

import bcrypt
import jwt
from pydantic import BaseModel
from fastapi import FastAPI, HTTPException, Header, WebSocket, WebSocketDisconnect, status
import httpx
import uvicorn

try:
    from telemetry import (
        setup_telemetry,
        apply_fault_injection,
        execute_with_retry,
        create_slo_histogram,
    )
except ImportError:
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../libs")))
    from telemetry import (
        setup_telemetry,
        apply_fault_injection,
        execute_with_retry,
        create_slo_histogram,
    )

PORT = int(os.environ.get("PORT", "8022"))
JWT_SECRET = os.environ.get("JWT_SECRET", "super-secret-key-2026")
START_TIME = time.time()

# Downstream URLs (6 core backend services)
CATALOG_URL = os.environ.get("CATALOG_URL", "http://localhost:8002")
INVENTORY_URL = os.environ.get("INVENTORY_URL", "http://localhost:8005")
PAYMENT_URL = os.environ.get("PAYMENT_URL", "http://localhost:8006")
TRACKING_URL = os.environ.get("TRACKING_URL", os.environ.get("GEO_URL", "http://localhost:8008"))
NOTIFICATION_URL = os.environ.get("NOTIFICATION_URL", "http://localhost:8011")
ORDER_URL = os.environ.get("ORDER_URL", "http://localhost:8014")


# ------------------------------------------------------------------------------
# Lifespan (Graceful Shutdown)
# ------------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    shutdown_drain_sec = int(os.environ.get("SHUTDOWN_DRAIN_SECONDS", "5"))
    await asyncio.sleep(shutdown_drain_sec)


app = FastAPI(title="BFF Customer & Edge Gateway API", version="1.2.0", lifespan=lifespan)

# ------------------------------------------------------------------------------
# 1. Unified SRE Telemetry Initialization
# ------------------------------------------------------------------------------
logger = setup_telemetry(app, service_name="bff-customer", service_version="1.2.0")

CHECKOUT_DURATION_SECONDS = create_slo_histogram(
    name="checkout_duration_seconds",
    description="Duration of checkout requests in seconds",
)


# ------------------------------------------------------------------------------
# 2. In-Gateway Auth & Cart State (Redis-backed in cluster)
# ------------------------------------------------------------------------------
def _hash_password(pwd: str) -> str:
    return bcrypt.hashpw(pwd.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _check_password(pwd: str, hashed: str) -> bool:
    return bcrypt.checkpw(pwd.encode("utf-8"), hashed.encode("utf-8"))


users_store: Dict[str, dict] = {
    "customer@totem.ops": {
        "user_id": "usr-cust-01",
        "email": "customer@totem.ops",
        "password_hash": _hash_password("password123"),
        "full_name": "Alice Customer",
        "role": "customer",
    },
    "courier@totem.ops": {
        "user_id": "usr-cour-01",
        "email": "courier@totem.ops",
        "password_hash": _hash_password("password123"),
        "full_name": "Bob Courier",
        "role": "courier",
    },
    "merchant@totem.ops": {
        "user_id": "usr-merch-01",
        "email": "merchant@totem.ops",
        "password_hash": _hash_password("password123"),
        "full_name": "Charlie Merchant",
        "role": "merchant",
    },
}

carts_store: Dict[str, dict] = {}


# ------------------------------------------------------------------------------
# 3. Schemas
# ------------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str
    role: Optional[str] = "customer"


class LoginRequest(BaseModel):
    email: str
    password: str


class CartItem(BaseModel):
    item_id: str
    name: str
    price_cents: int
    quantity: int


class AddCartItemRequest(BaseModel):
    restaurant_id: str
    item_id: str
    name: str
    price_cents: int
    quantity: int = 1


class CheckoutRequest(BaseModel):
    delivery_address: str
    delivery_lat: Optional[float] = 50.4501
    delivery_lon: Optional[float] = 30.5234
    promo_code: Optional[str] = ""
    payment_method: Optional[str] = "card"


class CancelCustomerOrderRequest(BaseModel):
    reason: Optional[str] = "Customer requested cancellation"


class UpdateOrderStatusRequest(BaseModel):
    status: str
    notes: Optional[str] = ""


class AcceptAssignmentRequest(BaseModel):
    assignment_id: str
    courier_id: str


# ------------------------------------------------------------------------------
# 4. Health & Readiness Probes
# ------------------------------------------------------------------------------
@app.get("/healthz")
def liveness():
    return {
        "status": "SERVING",
        "service": "bff-customer",
        "uptime_seconds": int(time.time() - START_TIME),
    }


@app.get("/readyz")
def readiness():
    return {"status": "READY", "service": "bff-customer"}


# ------------------------------------------------------------------------------
# 5. Auth & Cart Endpoints (consolidated from identity & cart)
# ------------------------------------------------------------------------------
@app.post("/api/v1/auth/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest):
    apply_fault_injection("auth_register", logger=logger)
    if req.email in users_store:
        raise HTTPException(status_code=400, detail="User already exists")
    user_id = f"usr-{uuid.uuid4().hex[:8]}"
    users_store[req.email] = {
        "user_id": user_id,
        "email": req.email,
        "password_hash": _hash_password(req.password),
        "full_name": req.full_name,
        "role": req.role or "customer",
    }
    return {"user_id": user_id, "email": req.email, "role": req.role or "customer"}


@app.post("/api/v1/auth/login")
def login(req: LoginRequest):
    apply_fault_injection("auth_login", logger=logger)
    u = users_store.get(req.email)
    if not u or not _check_password(req.password, u["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    payload = {
        "sub": u["user_id"],
        "email": u["email"],
        "role": u["role"],
        "exp": int(time.time()) + 86400,
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    return {
        "access_token": token,
        "token_type": "Bearer",
        "user_id": u["user_id"],
        "role": u["role"],
    }


def _get_cart(user_id: str) -> dict:
    if user_id not in carts_store:
        carts_store[user_id] = {"user_id": user_id, "restaurant_id": "", "items": {}, "updated_at": int(time.time())}
    c = carts_store[user_id]
    items_list = list(c["items"].values())
    subtotal = sum(it["quantity"] * it["price_cents"] for it in items_list)
    return {
        "user_id": user_id,
        "restaurant_id": c["restaurant_id"],
        "items": items_list,
        "subtotal_cents": subtotal,
        "updated_at": c["updated_at"],
    }


@app.get("/api/v1/cart")
def get_cart(x_user_id: str = Header("default-customer")):
    return _get_cart(x_user_id)


@app.post("/api/v1/cart/items")
def add_to_cart(req: AddCartItemRequest, x_user_id: str = Header("default-customer")):
    if x_user_id not in carts_store:
        carts_store[x_user_id] = {"user_id": x_user_id, "restaurant_id": req.restaurant_id, "items": {}, "updated_at": int(time.time())}
    c = carts_store[x_user_id]
    if c["restaurant_id"] and c["restaurant_id"] != req.restaurant_id:
        c["restaurant_id"] = req.restaurant_id
        c["items"] = {}
    elif not c["restaurant_id"]:
        c["restaurant_id"] = req.restaurant_id

    if req.item_id in c["items"]:
        c["items"][req.item_id]["quantity"] += max(req.quantity, 1)
    else:
        c["items"][req.item_id] = {
            "item_id": req.item_id,
            "name": req.name,
            "price_cents": req.price_cents,
            "quantity": max(req.quantity, 1),
        }
    c["updated_at"] = int(time.time())
    return _get_cart(x_user_id)


@app.delete("/api/v1/cart")
def clear_cart(x_user_id: str = Header("default-customer")):
    carts_store.pop(x_user_id, None)
    return {"success": True}


# ------------------------------------------------------------------------------
# 6. Catalog & Checkout (CUJ-1) & Tracking (CUJ-2)
# ------------------------------------------------------------------------------
@app.get("/api/v1/restaurants")
def list_restaurants(cuisine: Optional[str] = None):
    params = {"cuisine": cuisine} if cuisine else {}
    res = execute_with_retry("GET", f"{CATALOG_URL}/api/v1/restaurants", params=params, logger=logger)
    return res.json()


@app.get("/api/v1/restaurants/{restaurant_id}/menu")
def get_restaurant_menu(restaurant_id: str):
    res = execute_with_retry("GET", f"{CATALOG_URL}/api/v1/restaurants/{restaurant_id}/menu", logger=logger)
    return res.json()


@app.post("/api/v1/checkout")
def checkout(req: CheckoutRequest, x_user_id: str = Header("default-customer")):
    start_checkout_time = time.time()
    status_label = "success"

    try:
        apply_fault_injection("checkout", logger=logger)
        logger.info(f"Starting checkout for customer {x_user_id}")

        cart = _get_cart(x_user_id)
        if not cart.get("items"):
            status_label = "error"
            raise HTTPException(status_code=400, detail="Cart is empty")

        order_payload = {
            "customer_id": x_user_id,
            "restaurant_id": cart["restaurant_id"],
            "items": cart["items"],
            "delivery_address": req.delivery_address,
            "delivery_lat": req.delivery_lat,
            "delivery_lon": req.delivery_lon,
            "promo_code": req.promo_code,
            "payment_method": req.payment_method,
        }
        order_res = execute_with_retry("POST", f"{ORDER_URL}/api/v1/orders", json_data=order_payload, timeout=5.0, logger=logger)
        if order_res.status_code != 201:
            status_label = "error"
            raise HTTPException(status_code=order_res.status_code, detail=order_res.text)

        carts_store.pop(x_user_id, None)
        logger.info(f"Checkout completed successfully for customer {x_user_id}")
        return order_res.json()

    except Exception:
        status_label = "error"
        raise
    finally:
        duration = time.time() - start_checkout_time
        CHECKOUT_DURATION_SECONDS.record(duration, {"status": status_label})


@app.get("/api/v1/orders/{order_id}")
def get_order_tracking(order_id: str):
    res = execute_with_retry("GET", f"{ORDER_URL}/api/v1/orders/{order_id}", logger=logger)
    if res.status_code != 200:
        raise HTTPException(status_code=404, detail="Order not found")
    order = res.json()

    courier_loc = None
    if order.get("courier_id"):
        try:
            geo_res = execute_with_retry("GET", f"{TRACKING_URL}/api/v1/geo/location/{order['courier_id']}", timeout=1.0, logger=logger)
            if geo_res.status_code == 200:
                courier_loc = geo_res.json()
        except Exception:
            pass
    order["courier_location"] = courier_loc
    return order


@app.post("/api/v1/orders/{order_id}/cancel")
def cancel_order(order_id: str, req: Optional[CancelCustomerOrderRequest] = None):
    reason = req.reason if req else "Customer requested cancellation"
    res = execute_with_retry("POST", f"{ORDER_URL}/api/v1/orders/{order_id}/cancel", json_data={"reason": reason}, logger=logger)
    if res.status_code != 200:
        raise HTTPException(status_code=res.status_code, detail=res.text)
    return res.json()


# ------------------------------------------------------------------------------
# 7. Partner Order State Transitions (Merchant / Courier)
# ------------------------------------------------------------------------------
@app.post("/api/v1/merchant/orders/{order_id}/status")
def update_order_status(order_id: str, req: UpdateOrderStatusRequest):
    res = execute_with_retry("PUT", f"{ORDER_URL}/api/v1/orders/{order_id}/status", json_data=req.model_dump(), logger=logger)
    if res.status_code != 200:
        raise HTTPException(status_code=res.status_code, detail=res.text)
    return res.json()


@app.post("/api/v1/merchant/orders/{order_id}/accept")
def accept_order(order_id: str):
    return update_order_status(order_id, UpdateOrderStatusRequest(status="ACCEPTED", notes="Accepted by kitchen"))


@app.post("/api/v1/merchant/orders/{order_id}/cooking")
def start_cooking_order(order_id: str):
    return update_order_status(order_id, UpdateOrderStatusRequest(status="COOKING", notes="Chef started cooking"))


@app.post("/api/v1/merchant/orders/{order_id}/ready")
def mark_order_ready(order_id: str):
    return update_order_status(order_id, UpdateOrderStatusRequest(status="READY_FOR_PICKUP", notes="Food packed"))


@app.post("/api/v1/courier/orders/{order_id}/pickup")
def mark_picked_up(order_id: str):
    return update_order_status(order_id, UpdateOrderStatusRequest(status="PICKED_UP"))


@app.post("/api/v1/courier/orders/{order_id}/deliver")
def mark_delivered_by_id(order_id: str):
    order_data = update_order_status(order_id, UpdateOrderStatusRequest(status="DELIVERED"))
    courier_id = order_data.get("courier_id")
    if courier_id:
        try:
            execute_with_retry("PUT", f"{TRACKING_URL}/api/v1/geo/couriers/{courier_id}/status", json_data={"is_available": True}, logger=logger)
        except Exception as e:
            logger.warning(f"Failed to release courier {courier_id}: {e}")
    return order_data


@app.websocket("/ws/location")
async def websocket_location(websocket: WebSocket):
    await websocket.accept()
    async with httpx.AsyncClient(timeout=3.0) as client:
        try:
            while True:
                data = await websocket.receive_json()
                await client.post(f"{TRACKING_URL}/api/v1/geo/location", json={
                    "courier_id": data.get("courier_id", "courier-01"),
                    "latitude": data.get("latitude", 50.4501),
                    "longitude": data.get("longitude", 30.5234),
                    "speed_kmh": data.get("speed_kmh", 15.0),
                    "heading": data.get("heading", 90.0),
                })
                await websocket.send_json({"status": "ACK", "timestamp": int(time.time())})
        except WebSocketDisconnect:
            pass


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
