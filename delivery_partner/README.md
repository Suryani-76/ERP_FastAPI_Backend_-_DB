# ERP_Delivery — Delivery Partner App (`delivery_partner/`)

Repository: `https://github.com/Suryani-76/ERP_Delivery`

This module implements the **Delivery Partner / Rider** persona for last-mile cold-chain execution: route/stop lists, dispatch temperature checks, OTP-verified Proof of Delivery (POD), failed delivery handling, and shift-end crate/cash reconciliation.

## Folder Contents

| File | Purpose |
| :--- | :--- |
| `schemas.py` | Pydantic models for rider login, shift start temperature, stop delivery POD, failed delivery reason codes, and shift close reconciliation. |
| `service.py` | Core delivery execution: OTP verification, **immutable `ProofOfDelivery`**, batch stock consumption, food-safety quarantine on `leakage_damage`, and shift close reconciliation. |
| `router.py` | FastAPI router mounted at `/api/delivery/*` enforcing `delivery` RBAC role checks. |
| `ui/index.html` | Tailwind CSS Delivery Partner web app. |
| `ui/app.js` | Frontend controller for viewing assigned routes, starting shifts, verifying customer OTPs, reporting failed stops, and closing shifts. |

## Key Capabilities & Code Flow

1. **Assigned Routes & Stop List (`/routes`)**
   - Returns all `Route` records assigned to the authenticated rider, with ordered `RouteStop` details (order number, channel, address snapshot, slot, payment method).
2. **Shift Start & Cold-Chain Check (`/routes/{id}/start-shift`)**
   - Validates `dispatch_temp_c <= COLD_CHAIN_MAX_TEMP_C` (6.0°C) before transitioning route stops to `out_for_delivery`.
3. **OTP Verification & Immutable POD (`/stops/{id}/deliver`)**
   - Verifies customer's 4-digit `delivery_otp` and creates a `ProofOfDelivery` record.
   - **Immutability:** Once recorded, any duplicate delivery/POD attempt is rejected (`400`).
   - Consumes reserved quantity from the allocated `BatchLot` and records COD cash collection if applicable.
4. **Failed Delivery & Food Safety Quarantine (`/stops/{id}/fail`)**
   - Records structured reason codes (`customer_absent`, `address_issue`, `vehicle_issue`, `leakage_damage`, `route_delay`).
   - **Food-Safety Rule:** If `reason_code == "leakage_damage"`, the allocated batch is marked `quarantine` so damaged food never re-enters saleable stock.
5. **Shift-End Reconciliation (`/routes/{id}/close-shift`)**
   - Records `crates_returned`, cash handed over, and closes the shift with an audit log.

## Demo Credentials
- **Mobile:** `9000000004` | **OTP:** `1234`
- **UI URL:** `/delivery_partner/ui/index.html`
