#!/usr/bin/env python3
import subprocess
import time
import sys
import os
import httpx

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
VENV_PYTHON = os.path.join(WORKSPACE_ROOT, ".venv/bin/python")
if not os.path.exists(VENV_PYTHON):
    VENV_PYTHON = sys.executable

services_procs = []


def start_service(name: str, port: int, extra_env=None):
    env = os.environ.copy()
    env["PORT"] = str(port)
    if extra_env:
        env.update(extra_env)
    svc_dir = os.path.join(WORKSPACE_ROOT, "services", name)
    p = subprocess.Popen([VENV_PYTHON, "main.py"], cwd=svc_dir, env=env)
    services_procs.append((name, p))


def cleanup():
    print("\n🛑 Stopping all services...")
    for name, p in services_procs:
        p.terminate()
    for name, p in services_procs:
        p.wait()
    print("✅ All services stopped.")


def main():
    try:
        print("🚀 Starting ALL 7 Pure FastAPI Microservices...")

        start_service("catalog", 8002)
        start_service("inventory", 8005)
        start_service("payment", 8006)
        start_service("tracking", 8008)
        start_service("notification", 8011)
        start_service("order", 8014)
        start_service("bff-customer", 8022)

        print("⏳ Waiting 4 seconds for all services to spin up...")
        time.sleep(4)

        client = httpx.Client(timeout=10.0)

        # 1. Test Healthz & Readyz across all 7 services
        print("\n--- 1. Testing Healthz & Readyz on all 7 services ---")
        ports = [
            (8002, "catalog"),
            (8005, "inventory"),
            (8006, "payment"),
            (8008, "tracking"),
            (8011, "notification"),
            (8014, "order"),
            (8022, "bff-customer"),
        ]
        for port, name in ports:
            ready = False
            r_ready_json = {}
            for _ in range(15):
                try:
                    r_live = client.get(f"http://localhost:{port}/healthz")
                    r_ready = client.get(f"http://localhost:{port}/readyz")
                    if r_live.status_code == 200 and r_ready.status_code == 200:
                        ready = True
                        r_ready_json = r_ready.json()
                        break
                except Exception:
                    time.sleep(1)
            assert ready, f"{name} failed to become ready on port {port} after 15 seconds"
            print(f"  ✓ {name:15} (:{port}) Liveness: OK | Readiness: {r_ready_json}")

        # 2. Test Auth & Catalog via bff-customer
        print("\n--- 2. Customer Auth & Catalog via bff-customer ---")
        login_res = client.post("http://localhost:8022/api/v1/auth/login", json={
            "email": "customer@totem.ops",
            "password": "password123"
        })
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"
        user_info = login_res.json()
        print(f"  ✓ Logged in as: {user_info['user_id']} ({user_info['role']})")

        rests_res = client.get("http://localhost:8022/api/v1/restaurants")
        assert rests_res.status_code == 200
        restaurants = rests_res.json()
        assert len(restaurants) >= 3
        restaurant_id = restaurants[0]["id"]
        print(f"  ✓ Catalog returned {len(restaurants)} restaurants")

        menu_res = client.get(f"http://localhost:8022/api/v1/restaurants/{restaurant_id}/menu")
        assert menu_res.status_code == 200
        items = menu_res.json()
        first_item = items[0]
        print(f"  ✓ First menu item: '{first_item['name']}' ({first_item['price_cents'] / 100:.2f} UAH)")

        # 3. Test Cart
        print("\n--- 3. Cart Operations ---")
        cart_add_res = client.post(
            "http://localhost:8022/api/v1/cart/items",
            headers={"x-user-id": user_info["user_id"]},
            json={
                "restaurant_id": restaurant_id,
                "item_id": first_item["id"],
                "name": first_item["name"],
                "price_cents": first_item["price_cents"],
                "quantity": 2
            }
        )
        assert cart_add_res.status_code == 200
        print(f"  ✓ Added 2x '{first_item['name']}' to cart, subtotal: {cart_add_res.json()['subtotal_cents']} cents")

        # 4. Test End-to-End Checkout (CUJ-1)
        print("\n--- 4. End-to-End Checkout Orchestration (CUJ-1) ---")
        checkout_res = client.post(
            "http://localhost:8022/api/v1/checkout",
            headers={"x-user-id": user_info["user_id"]},
            json={
                "delivery_address": "Khreshchatyk St 1, Kyiv",
                "delivery_lat": 50.4501,
                "delivery_lon": 30.5234,
                "promo_code": "TOTEM10",
                "payment_method": "apple_pay"
            }
        )
        assert checkout_res.status_code in (200, 201), f"Checkout failed: {checkout_res.text}"
        order_data = checkout_res.json()
        order_id = order_data["order_id"]
        print(f"  ✓ Order created successfully: {order_id}")
        print(f"    - Status: {order_data['status']}, Total: {order_data['total_cents']} cents, Courier: {order_data['courier_id']}")

        # 5. Full Order Lifecycle via bff-customer
        print("\n--- 5. Full Kitchen & Courier State Machine ---")
        for endpoint, expected_status in [
            (f"http://localhost:8022/api/v1/merchant/orders/{order_id}/accept", "ACCEPTED"),
            (f"http://localhost:8022/api/v1/merchant/orders/{order_id}/cooking", "COOKING"),
            (f"http://localhost:8022/api/v1/merchant/orders/{order_id}/ready", "READY_FOR_PICKUP"),
            (f"http://localhost:8022/api/v1/courier/orders/{order_id}/pickup", "PICKED_UP"),
            (f"http://localhost:8022/api/v1/courier/orders/{order_id}/deliver", "DELIVERED"),
        ]:
            res = client.post(endpoint)
            assert res.status_code == 200 and res.json()["status"] == expected_status
            print(f"  ✓ [{expected_status}]")

        # 6. Customer Track Order & Tracking ETA (CUJ-2)
        print("\n--- 6. Customer Track Order & ETA (CUJ-2) ---")
        track_res = client.get(f"http://localhost:8022/api/v1/orders/{order_id}")
        assert track_res.status_code == 200
        details = track_res.json()
        eta_res = client.post("http://localhost:8008/api/v1/eta/estimate", json={
            "restaurant_id": restaurant_id,
            "distance_km": 3.5,
            "items_count": 2,
            "transport_type": "BICYCLE"
        })
        assert eta_res.status_code == 200
        print(f"  ✓ Tracked order status={details['status']}, ETA={eta_res.json()['total_eta_minutes']}m")

        # 7. Order Cancellation & Refund Business Logic
        print("\n--- 7. Order Cancellation & Refund Policies ---")
        client.post(
            "http://localhost:8022/api/v1/cart/items",
            headers={"x-user-id": user_info["user_id"]},
            json={
                "restaurant_id": restaurant_id,
                "item_id": first_item["id"],
                "name": first_item["name"],
                "price_cents": first_item["price_cents"],
                "quantity": 1
            }
        )
        ord2_res = client.post(
            "http://localhost:8022/api/v1/checkout",
            headers={"x-user-id": user_info["user_id"]},
            json={"delivery_address": "Maidan Nezalezhnosti, Kyiv"}
        )
        ord2_id = ord2_res.json()["order_id"]
        ord2_total = ord2_res.json()["total_cents"]

        cancel2_res = client.post(f"http://localhost:8022/api/v1/orders/{ord2_id}/cancel", json={"reason": "Changed my mind"})
        assert cancel2_res.status_code == 200
        cancel2_data = cancel2_res.json()
        assert cancel2_data["refund_percentage"] == 100
        assert cancel2_data["refund_amount_cents"] == ord2_total
        print(f"  ✓ Case A passed: Order {ord2_id} cancelled prior to cooking -> 100% refund")

        client.post(
            "http://localhost:8022/api/v1/cart/items",
            headers={"x-user-id": user_info["user_id"]},
            json={
                "restaurant_id": restaurant_id,
                "item_id": first_item["id"],
                "name": first_item["name"],
                "price_cents": first_item["price_cents"],
                "quantity": 1
            }
        )
        ord3_res = client.post(
            "http://localhost:8022/api/v1/checkout",
            headers={"x-user-id": user_info["user_id"]},
            json={"delivery_address": "Podil, Kyiv"}
        )
        ord3_id = ord3_res.json()["order_id"]
        ord3_total = ord3_res.json()["total_cents"]
        client.post(f"http://localhost:8022/api/v1/merchant/orders/{ord3_id}/accept")
        client.post(f"http://localhost:8022/api/v1/merchant/orders/{ord3_id}/cooking")

        cancel3_res = client.post(f"http://localhost:8022/api/v1/orders/{ord3_id}/cancel", json={"reason": "Took too long"})
        assert cancel3_res.status_code == 200
        cancel3_data = cancel3_res.json()
        assert cancel3_data["refund_percentage"] == 50
        assert cancel3_data["refund_amount_cents"] == int(ord3_total * 0.5)
        print(f"  ✓ Case B passed: Order {ord3_id} cancelled during COOKING -> 50% refund")

        cancel1_res = client.post(f"http://localhost:8022/api/v1/orders/{order_id}/cancel")
        assert cancel1_res.status_code == 400
        print(f"  ✓ Case C passed: Attempt to cancel DELIVERED order {order_id} was rejected with HTTP 400")

        # 8. Review (via catalog) & Audit Event (via notification)
        print("\n--- 8. Review (Catalog) & Audit Events (Notification) ---")
        rev_res = client.post("http://localhost:8002/api/v1/reviews", json={
            "order_id": order_id,
            "user_id": user_info["user_id"],
            "restaurant_id": restaurant_id,
            "rating": 5,
            "comment": "Delicious food and super fast delivery!"
        })
        assert rev_res.status_code == 200
        print(f"  ✓ Review recorded in catalog: rating={rev_res.json()['rating']}")

        events_res = client.get("http://localhost:8011/api/v1/analytics/events")
        assert events_res.status_code == 200 and len(events_res.json()) >= 1
        print(f"  ✓ Audit events recorded in notification: {len(events_res.json())} event(s)")

        print("\n🎉 ALL 7 PURE FASTAPI MICROSERVICES PASSED END-TO-END TEST 100%!")
        return 0

    except Exception as e:
        print(f"\n❌ Test failed: {e}", file=sys.stderr)
        return 1
    finally:
        cleanup()


if __name__ == "__main__":
    sys.exit(main())
