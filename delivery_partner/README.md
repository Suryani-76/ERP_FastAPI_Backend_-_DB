# ERP_Delivery_Protal — Delivery Partner Portal (`delivery_partner/`)

Repository: `https://github.com/Suryani-76/ERP_Delivery_Protal`

This module implements the **Delivery Partner / Rider** persona for last-mile cold-chain execution: route & stop lists, dispatch temperature checks, OTP-verified immutable Proof of Delivery (POD), failed delivery handling with food-safety quarantine, and shift-end crate/cash reconciliation.

---

## Folder Contents

| File | Purpose |
| :--- | :--- |
| `schemas.py` | Pydantic v2 models for rider login, shift start temperature, stop delivery POD, failed delivery reason codes, and shift close reconciliation. |
| `service.py` | Core delivery execution: OTP verification, **immutable `ProofOfDelivery`**, batch stock consumption, food-safety quarantine on `leakage_damage`, and shift-end reconciliation. |
| `router.py` | FastAPI router mounted at `/api/delivery/*` enforcing `delivery` RBAC role checks. |
| `ui/index.html` | Tailwind CSS Delivery Partner portal UI. |
| `ui/app.js` | Frontend controller for viewing assigned routes, starting shifts, verifying customer OTPs, reporting failed stops, and closing shifts. |

---

## Key Capabilities & API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/delivery/auth/login` | Rider OTP login issuing HMAC bearer token |
| `GET` | `/api/delivery/routes` | Assigned routes and ordered stop list (B2C + B2B) |
| `POST` | `/api/delivery/routes/{id}/start-shift` | Cold-chain gate (`dispatch_temp_c <= 6.0°C`) & sets stops to `out_for_delivery` |
| `POST` | `/api/delivery/stops/{id}/deliver` | Verifies 4-digit customer OTP, creates immutable `ProofOfDelivery`, consumes reserved batch qty, settles COD |
| `POST` | `/api/delivery/stops/{id}/fail` | Records failure reason (`customer_absent`, `address_issue`, `vehicle_issue`, `leakage_damage`, `route_delay`); auto-quarantines batch on `leakage_damage` |
| `POST` | `/api/delivery/routes/{id}/close-shift` | Records `crates_returned`, cash handover, closes shift & logs audit entry |

---

## Running Locally (via Core Repo)

```powershell
docker compose up --build -d
```

- **Delivery Partner UI:** `http://localhost:8001/delivery_partner/ui/index.html`
- **Swagger / OpenAPI Docs:** `http://localhost:8001/docs`
- **Demo Credentials:** Mobile `9000000004` | OTP `1234` (**Vikram Singh**)
