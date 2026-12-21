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
        r = client.post("/api/b2b/auth/request-otp", json={"mobile": "9000000002"})
        assert r.status_code == 200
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


def test_v2_edge_b2c_and_b2b_enhancements():
    import hashlib
    import hmac
    import json
    from shared.config import settings

    with TestClient(app) as client:
        # 1. Edge public serviceability & catalog reads + RFC 7807 problem+json on error
        svc = client.get("/edge/public/serviceability/560001")
        assert svc.status_code == 200
        assert "earliest_delivery_date" in svc.json()

        bad_svc = client.get("/edge/public/serviceability/560099")
        assert bad_svc.status_code == 400
        assert "application/problem+json" in bad_svc.headers["content-type"]

        cat = client.get("/edge/public/catalog?q=Milk")
        assert cat.status_code == 200
        assert len(cat.json()) >= 1
        assert cat.json()[0]["variants"][0]["available_stock"] > 0

        # 2. B2C Wallet top-up (idempotent) + Razorpay webhook + Subscription preview + Idempotent checkout + SSE
        r = client.post("/api/b2c/auth/request-otp", json={"mobile": "9000000001"})
        r = client.post("/api/b2c/auth/verify-otp", json={"mobile": "9000000001", "otp": "1234"})
        b2c_token = r.json()["access_token"]
        b2c_headers = {"Authorization": f"Bearer {b2c_token}"}
        b2c_user_id = r.json()["user"]["id"]

        w1 = client.post(
            "/api/b2c/wallet/topup",
            json={"amount": 250.0, "payment_method": "upi"},
            headers={**b2c_headers, "Idempotency-Key": "topup-key-1"},
        )
        assert w1.status_code == 200
        w2 = client.post(
            "/api/b2c/wallet/topup",
            json={"amount": 250.0, "payment_method": "upi"},
            headers={**b2c_headers, "Idempotency-Key": "topup-key-1"},
        )
        assert w2.json()["transaction_id"] == w1.json()["transaction_id"]

        # Signed Razorpay webhook intake + duplicate ignore
        wh_body = json.dumps({"event_id": "evt_rzp_001", "event": "payment.captured", "user_id": b2c_user_id, "amount": 100.0}).encode()
        sig = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode(), wh_body, hashlib.sha256).hexdigest()
        wh_res = client.post("/edge/webhooks/razorpay", content=wh_body, headers={"X-Razorpay-Signature": sig})
        assert wh_res.status_code == 200
        assert wh_res.json()["wallet_credited"] is True
        wh_dup = client.post("/edge/webhooks/razorpay", content=wh_body, headers={"X-Razorpay-Signature": sig})
        assert wh_dup.json()["status"] == "duplicate_ignored"

        # Subscription 30-day calendar preview
        prev = client.post(
            "/api/b2c/subscriptions/preview",
            json={"frequency": "daily", "start_date": date.today().isoformat(), "horizon_days": 30, "items": [{"variant_id": 1, "quantity": 1}]},
            headers=b2c_headers,
        )
        assert prev.status_code == 200
        assert prev.json()["delivery_count"] == 30

        # Edge validate + Idempotent checkout + SSE stream
        addrs = client.get("/api/b2c/addresses", headers=b2c_headers).json()
        val = client.post(
            "/edge/checkout/validate",
            json={"channel": "b2c", "pin_code": addrs[0]["pin_code"], "delivery_slot": "06:00-08:00", "payment_method": "wallet", "items": [{"variant_id": 1, "quantity": 2}]},
            headers=b2c_headers,
        )
        assert val.status_code == 200
        assert val.json()["valid"] is True

        client.post("/api/b2c/cart/items", json={"variant_id": 1, "quantity": 2}, headers=b2c_headers)
        c1 = client.post(
            "/api/b2c/checkout",
            json={"address_id": addrs[0]["id"], "delivery_slot": "06:00-08:00", "payment_method": "wallet"},
            headers={**b2c_headers, "Idempotency-Key": "chk-key-1"},
        )
        c2 = client.post(
            "/api/b2c/checkout",
            json={"address_id": addrs[0]["id"], "delivery_slot": "06:00-08:00", "payment_method": "wallet"},
            headers={**b2c_headers, "Idempotency-Key": "chk-key-1"},
        )
        assert c1.status_code == 200
        assert c1.json()["order_number"] == c2.json()["order_number"]

        sse = client.get(f"/edge/orders/{c1.json()['order_id']}/stream?token={b2c_token}")
        assert sse.status_code == 200
        assert "event: order_status" in sse.text

        # 3. B2B Approval chain + Recurring Order Template
        r = client.post("/api/b2b/auth/request-otp", json={"mobile": "9000000002"})
        r = client.post("/api/b2b/auth/verify-otp", json={"mobile": "9000000002", "otp": "1234"})
        b2b_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        branch_id = client.get("/api/b2b/dashboard", headers=b2b_headers).json()["branches"][0]["id"]

        hold_order = client.post(
            "/api/b2b/orders",
            json={"branch_id": branch_id, "po_number": "PO-APPR-01", "payment_method": "credit", "require_approval": True, "items": [{"variant_id": 1, "quantity": 5}]},
            headers={**b2b_headers, "Idempotency-Key": "b2b-appr-1"},
        )
        assert hold_order.status_code == 200
        assert hold_order.json()["approval_status"] == "pending_approval"
        assert hold_order.json()["status"] == "on_hold"

        approvals = client.get("/api/b2b/approvals", headers=b2b_headers).json()
        pending = [a for a in approvals if a["po_number"] == "PO-APPR-01"][0]
        dec = client.post(
            f"/api/b2b/approvals/{pending['approval_id']}/decision",
            json={"decision": "approve", "notes": "Finance approved"},
            headers=b2b_headers,
        )
        assert dec.status_code == 200
        assert dec.json()["order_status"] == "confirmed"

        tmpl = client.post(
            "/api/b2b/templates",
            json={"branch_id": branch_id, "name": "Mon/Thu Milk", "weekdays": "Mon,Thu", "items": [{"variant_id": 1, "quantity": 5}]},
            headers=b2b_headers,
        )
        assert tmpl.status_code == 200
        trig = client.post(f"/api/b2b/templates/{tmpl.json()['template_id']}/order", json={}, headers=b2b_headers)
        assert trig.status_code == 200
        assert trig.json()["status"] == "confirmed"


def test_b2c_figjam_complete_portal_flow():
    from datetime import timedelta

    with TestClient(app) as client:
        # 1. Auth (send-otp / verify-otp) + Profile & Addresses
        assert client.post("/api/b2c/auth/send-otp", json={"mobile": "9000000001"}).status_code == 200
        tok = client.post("/api/b2c/auth/verify-otp", json={"mobile": "9000000001", "otp": "1234"}).json()["access_token"]
        b2c_h = {"Authorization": f"Bearer {tok}"}

        prof = client.get("/api/b2c/users/profile", headers=b2c_h)
        assert prof.status_code == 200
        assert client.patch("/api/b2c/users/profile", json={"preferred_language": "en"}, headers=b2c_h).status_code == 200

        addrs = client.get("/api/b2c/users/addresses", headers=b2c_h).json()
        assert len(addrs) >= 1
        addr_id = addrs[0]["id"]

        # 2. Serviceability & Catalog
        assert client.get("/api/b2c/serviceability/check?pin_code=560001").status_code == 200
        cats = client.get("/api/b2c/catalog/categories").json()["categories"]
        assert "Milk" in cats
        prods = client.get("/api/b2c/catalog/products?category=Milk").json()
        assert len(prods) >= 1
        assert client.get(f"/api/b2c/catalog/products/{prods[0]['id']}").status_code == 200

        # 3. Cart (add, patch, delete) + Checkout Summary + Payment + Order + Cancel
        client.post("/api/b2c/cart/items", json={"variant_id": 1, "quantity": 2}, headers=b2c_h)
        assert client.patch("/api/b2c/cart/items/1", json={"quantity": 3}, headers=b2c_h).status_code == 200
        summ = client.post(
            "/api/b2c/checkout/summary",
            json={"address_id": addr_id, "delivery_slot": "06:00-08:00", "coupon_code": "FRESH10"},
            headers=b2c_h,
        )
        assert summ.status_code == 200
        assert summ.json()["discount_amount"] > 0

        assert client.get("/api/b2c/payments/methods", headers=b2c_h).status_code == 200
        pay_init = client.post("/api/b2c/payments/initiate", json={"amount": summ.json()["total_amount"], "method": "online"}, headers=b2c_h)
        assert pay_init.status_code == 200
        assert client.post("/api/b2c/payments/verify", json={"payment_ref": pay_init.json()["payment_ref"]}, headers=b2c_h).status_code == 200

        ord_res = client.post(
            "/api/b2c/orders",
            json={"address_id": addr_id, "delivery_slot": "06:00-08:00", "payment_method": "wallet"},
            headers=b2c_h,
        )
        assert ord_res.status_code == 200
        order_id = ord_res.json()["order_id"]
        assert client.get(f"/api/b2c/orders/{order_id}/track", headers=b2c_h).status_code == 200
        assert client.get(f"/api/b2c/orders/{order_id}/invoice", headers=b2c_h).status_code == 200
        cancel_res = client.post(f"/api/b2c/orders/{order_id}/cancel", json={"reason": "Changed mind"}, headers=b2c_h)
        assert cancel_res.status_code == 200
        assert cancel_res.json()["refunded_to_wallet"] is True

        # 4. Warehouse pack -> Delivery complete -> Return -> Reverse Pickup -> Verify & Wallet Refund
        client.post("/api/b2c/cart/items", json={"variant_id": 2, "quantity": 2}, headers=b2c_h)
        ord2 = client.post(
            "/api/b2c/orders",
            json={"address_id": addr_id, "delivery_slot": "06:00-08:00", "payment_method": "wallet"},
            headers=b2c_h,
        ).json()
        admin_tok = client.post("/api/admin/auth/login", json={"mobile": "9000000003", "otp": "1234"}).json()["access_token"]
        admin_h = {"Authorization": f"Bearer {admin_tok}"}
        rider_tok = client.post("/api/delivery/auth/login", json={"mobile": "9000000004", "otp": "1234"}).json()["access_token"]
        rider_h = {"Authorization": f"Bearer {rider_tok}"}

        assert client.get("/api/b2c/warehouse/orders", headers=admin_h).status_code == 200
        assert client.patch(f"/api/b2c/warehouse/orders/{ord2['order_id']}/pack", headers=admin_h).status_code == 200
        assert client.patch(f"/api/b2c/delivery/orders/{ord2['order_id']}/out-for-delivery", headers=rider_h).status_code == 200
        assert client.post(
            f"/api/b2c/delivery/orders/{ord2['order_id']}/complete",
            json={"otp": ord2["delivery_otp"], "signature_name": "Ananya"},
            headers=rider_h,
        ).status_code == 200

        proof = client.post("/api/b2c/returns/upload-proof", json={"order_id": ord2["order_id"], "filename": "leak.jpg"}, headers=b2c_h)
        assert proof.status_code == 200
        ret = client.post(
            "/api/b2c/returns",
            json={"order_id": ord2["order_id"], "claim_type": "leakage", "description": "Bottle leaked", "evidence_url": proof.json()["evidence_url"]},
            headers=b2c_h,
        ).json()
        assign = client.post(f"/api/b2c/returns/{ret['return_id']}/assign", json={"rider_user_id": 4}, headers=admin_h).json()
        assert client.get(f"/api/b2c/delivery/returns/{ret['return_id']}", headers=rider_h).status_code == 200
        ver = client.post(
            f"/api/b2c/returns/{ret['return_id']}/verify",
            json={"otp": assign["verification_otp"]},
            headers=rider_h,
        )
        assert ver.status_code == 200
        assert ver.json()["status"] == "approved_refund"

        # 5. Subscription Lifecycle (/api/b2c + /api/v1 aliases)
        assert client.get("/api/b2c/subscription/plans").status_code == 200
        assert client.get("/api/b2c/subscriptions/delivery-slots?pin_code=560001").status_code == 200
        val_sub = client.post(
            "/api/v1/subscription/validate",
            json={"address_id": addr_id, "frequency": "daily", "start_date": date.today().isoformat(), "plan_months": 1, "items": [{"variant_id": 1, "quantity": 1}]},
            headers=b2c_h,
        )
        assert val_sub.status_code == 200
        sub_id = client.post(
            "/api/b2c/subscriptions",
            json={"address_id": addr_id, "frequency": "daily", "start_date": date.today().isoformat(), "items": [{"variant_id": 1, "quantity": 1}]},
            headers=b2c_h,
        ).json()["subscription_id"]

        assert client.get(f"/api/v1/subscriptions/{sub_id}", headers=b2c_h).status_code == 200
        assert client.post(
            f"/api/b2c/subscriptions/{sub_id}/pause",
            json={"paused_from": (date.today() + timedelta(days=2)).isoformat(), "paused_to": (date.today() + timedelta(days=5)).isoformat()},
            headers=b2c_h,
        ).status_code == 200
        assert client.post(f"/api/b2c/subscriptions/{sub_id}/resume", headers=b2c_h).status_code == 200
        assert client.post(
            f"/api/b2c/subscriptions/{sub_id}/skip",
            json={"skip_date": (date.today() + timedelta(days=3)).isoformat()},
            headers=b2c_h,
        ).status_code == 200
        assert client.post(
            f"/api/b2c/subscriptions/{sub_id}/upgrade",
            json={"frequency": "alternate_day", "items": [{"variant_id": 1, "quantity": 2}]},
            headers=b2c_h,
        ).status_code == 200
        assert client.post(f"/api/b2c/subscriptions/{sub_id}/renew", json={"extend_days": 30}, headers=b2c_h).status_code == 200
        assert client.get(f"/api/v1/subscriptions/{sub_id}/deliveries", headers=b2c_h).status_code == 200


def test_b2b_figjam_complete_portal_flow():
    with TestClient(app) as client:
        # 1. Auth (/api/auth/*)
        assert client.post("/api/auth/send-otp", json={"mobile": "9000000002"}).status_code == 200
        tok = client.post("/api/auth/verify-otp", json={"mobile": "9000000002", "otp": "1234"}).json()["access_token"]
        b2b_h = {"Authorization": f"Bearer {tok}"}
        admin_tok = client.post("/api/admin/auth/login", json={"mobile": "9000000003", "otp": "1234"}).json()["access_token"]
        admin_h = {"Authorization": f"Bearer {admin_tok}"}

        # 2. KYC, Country docs, Business profile & ordering access
        assert client.get("/api/b2b/kyc/status", headers=b2b_h).status_code == 200
        assert client.get("/api/b2b/business/profile", headers=b2b_h).status_code == 200
        assert client.post("/api/kyc/india/upload", json={"doc_type": "PAN", "doc_number": "AABCH1234F"}, headers=b2b_h).status_code == 200
        assert client.post("/api/kyc/international/upload", json={"doc_type": "Trade Licence", "doc_number": "TL-UAE-01"}, headers=b2b_h).status_code == 200
        assert client.get("/api/b2b/ordering-access", headers=b2b_h).json()["can_order"] is True

        # 3. Quotations, Contracts & Product Catalog
        q_res = client.post("/api/b2b/quotations", json={"title": "Q4 Dairy Supply", "items": [{"variant_id": 1, "quantity": 10}]}, headers=b2b_h)
        assert q_res.status_code == 200
        qid = q_res.json()["quotation_id"]
        assert client.post(f"/api/b2b/quotations/{qid}/approve", headers=b2b_h).status_code == 200
        contracts = client.get("/api/b2b/contracts", headers=b2b_h).json()
        assert len(contracts) >= 1
        assert client.get(f"/api/b2b/contracts/{contracts[0]['id']}/prices", headers=b2b_h).status_code == 200
        prods = client.get("/api/products").json()
        assert client.get(f"/api/products/{prods[0]['id']}/pricing", headers=b2b_h).status_code == 200
        assert client.get(f"/api/products/{prods[0]['id']}/availability").status_code == 200

        # 4. Bulk Purchase Request -> Manager Approve -> Bulk Cart -> Purchase Order
        br = client.post("/api/b2b/bulk-requests", json={"items": [{"variant_id": 1, "quantity": 10}]}, headers=b2b_h).json()
        assert client.put(f"/api/manager/bulk-requests/{br['bulk_request_id']}/approve", headers=admin_h).status_code == 200
        assert client.post("/api/b2b/cart/items", json={"variant_id": 1, "quantity": 10}, headers=b2b_h).status_code == 200
        assert client.get("/api/b2b/cart", headers=b2b_h).status_code == 200

        branch_id = client.get("/api/b2b/dashboard", headers=b2b_h).json()["branches"][0]["id"]
        po = client.post(
            "/api/b2b/purchase-orders",
            json={"branch_id": branch_id, "po_number": "PO-FIGJAM-01", "payment_method": "credit", "require_approval": True, "items": [{"variant_id": 1, "quantity": 5}]},
            headers=b2b_h,
        ).json()
        po_id = po["purchase_order_id"]

        # 5. Credit Status, Multi-Country Payment Methods & Manager Order Approve
        assert client.get("/api/b2b/credit-limit", headers=b2b_h).status_code == 200
        assert client.get("/api/b2b/credit-status", headers=b2b_h).status_code == 200
        assert "UPI" in client.get("/api/payment-methods/IN").json()["methods"]
        assert "EFT" in client.get("/api/payment-methods/ZA").json()["methods"]
        assert client.put(f"/api/manager/orders/{po_id}/approve", headers=admin_h).status_code == 200
        assert client.get(f"/api/orders/{po_id}/approval-status", headers=b2b_h).json()["approval_status"] == "approved"

        # 6. Delivery, Return, Cancellation -> Admin Approve -> Credit Note & Invoices/Ledger
        assert client.get(f"/api/delivery/orders/{po_id}/tracking", headers=b2b_h).status_code == 200
        ret = client.post("/api/returns/requests", json={"order_id": po_id, "claim_type": "damage", "description": "Crushed crate"}, headers=b2b_h)
        assert ret.status_code == 200
        creq = client.post(f"/api/orders/{po_id}/cancel", json={"reason": "Damaged on arrival"}, headers=b2b_h).json()
        assert client.put(f"/api/admin/cancellations/{creq['cancellation_id']}/approve", headers=admin_h).status_code == 200
        assert client.get("/api/invoices", headers=b2b_h).status_code == 200
        assert client.get("/api/ledger", headers=b2b_h).status_code == 200
