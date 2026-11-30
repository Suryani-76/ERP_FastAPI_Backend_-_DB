"""End-to-end tests covering all 4 top-level personas (b2c, b2b, admin, delivery_partner) and db."""

from datetime import date
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.environ["DATABASE_URL"] = f"sqlite:///{PROJECT_ROOT / 'test_milk_app.db'}"

from fastapi.testclient import TestClient  # noqa: E402
from db.database import Base, engine  # noqa: E402
from main import app  # noqa: E402


def setup_module():
    Base.metadata.drop_all(bind=engine)


def teardown_module():
    test_db = PROJECT_ROOT / "test_milk_app.db"
    if test_db.exists():
        engine.dispose()
        test_db.unlink()


def test_end_to_end_four_personas():
    with TestClient(app) as client:
        # 1. B2C Persona
        r = client.post("/api/b2c/auth/request-otp", json={"mobile": "9000000001"})
        assert r.status_code == 200
        r = client.post("/api/b2c/auth/verify-otp", json={"mobile": "9000000001", "otp": "1234"})
        assert r.status_code == 200
        b2c_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        assert client.get("/api/b2c/serviceability/560099").status_code == 400

        client.post("/api/b2c/cart/items", json={"variant_id": 1, "quantity": 2}, headers=b2c_headers)
        addrs = client.get("/api/b2c/addresses", headers=b2c_headers).json()
        checkout = client.post(
            "/api/b2c/checkout",
            json={"address_id": addrs[0]["id"], "delivery_slot": "06:00-08:00", "payment_method": "wallet"},
            headers=b2c_headers,
        )
        assert checkout.status_code == 200
        b2c_order = checkout.json()
        assert b2c_order["payment_status"] == "paid"

        sub = client.post(
            "/api/b2c/subscriptions",
            json={
                "address_id": addrs[0]["id"],
                "frequency": "daily",
                "delivery_slot": "06:00-08:00",
                "start_date": date.today().isoformat(),
                "billing_method": "wallet",
                "items": [{"variant_id": 1, "quantity": 1}],
            },
            headers=b2c_headers,
        )
        assert sub.status_code == 200
        gen = client.post("/api/b2c/subscriptions/generate-due", headers=b2c_headers)
        assert gen.status_code == 200
        assert gen.json()["generated_count"] == 1

        # RBAC check
        assert client.get("/api/admin/dashboard", headers=b2c_headers).status_code == 403

        # 2. B2B Persona
        r = client.post("/api/b2b/auth/verify-otp", json={"mobile": "9000000002", "otp": "1234"})
        assert r.status_code == 200
        b2b_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        branch_id = client.get("/api/b2b/dashboard", headers=b2b_headers).json()["branches"][0]["id"]

        no_po = client.post(
            "/api/b2b/orders",
            json={"branch_id": branch_id, "payment_method": "credit", "items": [{"variant_id": 1, "quantity": 5}]},
            headers=b2b_headers,
        )
        assert no_po.status_code == 400

        b2b_order = client.post(
            "/api/b2b/orders",
            json={
                "branch_id": branch_id,
                "po_number": "PO-TEST-01",
                "payment_method": "credit",
                "items": [{"variant_id": 1, "quantity": 10}],
            },
            headers=b2b_headers,
        )
        assert b2b_order.status_code == 200
        assert b2b_order.json()["payment_status"] == "credit_approved"

        # 3. Admin Persona
        r = client.post("/api/admin/auth/login", json={"mobile": "9000000003", "otp": "1234"})
        assert r.status_code == 200
        admin_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        kpis = client.get("/api/admin/dashboard", headers=admin_headers).json()
        assert kpis["total_orders"] >= 3

        route_res = client.post(
            "/api/admin/routes/assign",
            json={
                "route_code": "RT-TEST-01",
                "rider_user_id": 4,
                "vehicle_number": "KA-01-9999",
                "order_ids": [b2c_order["order_id"], b2b_order.json()["order_id"]],
            },
            headers=admin_headers,
        )
        assert route_res.status_code == 200

        # 4. Delivery Partner Persona
        r = client.post("/api/delivery/auth/login", json={"mobile": "9000000004", "otp": "1234"})
        assert r.status_code == 200
        rider_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        routes = client.get("/api/delivery/routes", headers=rider_headers).json()
        route_id = routes[0]["route_id"]
        stop_1 = routes[0]["stops"][0]

        assert (
            client.post(
                f"/api/delivery/routes/{route_id}/start-shift",
                json={"dispatch_temp_c": 3.5},
                headers=rider_headers,
            ).status_code
            == 200
        )

        pod = client.post(
            f"/api/delivery/stops/{stop_1['stop_id']}/deliver",
            json={"otp": b2c_order["delivery_otp"], "signature_name": "Ananya", "delivered_temp_c": 3.9},
            headers=rider_headers,
        )
        assert pod.status_code == 200
        assert pod.json()["otp_verified"] is True

        # Immutable POD check
        assert (
            client.post(
                f"/api/delivery/stops/{stop_1['stop_id']}/deliver",
                json={"otp": b2c_order["delivery_otp"]},
                headers=rider_headers,
            ).status_code
            == 400
        )

        close = client.post(
            f"/api/delivery/routes/{route_id}/close-shift",
            json={"crates_returned": 2, "cash_handed_over": 0.0},
            headers=rider_headers,
        )
        assert close.status_code == 200
        assert close.json()["shift_status"] == "closed"
