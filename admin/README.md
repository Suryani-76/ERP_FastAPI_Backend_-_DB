# ERP_Admin — Admin & Operations Console (`admin/`)

Repository: `https://github.com/Suryani-76/ERP_Admin`

This module implements the **Admin & Operations** persona for centralized catalog management, FEFO batch & cold-chain QC, B2B KYC & credit approvals, route/rider assignment, and audit log oversight.

## Folder Contents

| File | Purpose |
| :--- | :--- |
| `schemas.py` | Pydantic models for admin login, product/variant creation, batch receiving, QC updates, KYC review, and route assignment. |
| `service.py` | Dashboard KPI aggregation (`compute_dashboard_kpis`) and route/stop assignment logic (`assign_orders_to_route`). |
| `router.py` | FastAPI router mounted at `/api/admin/*` enforcing `admin` RBAC role checks. |
| `ui/index.html` | Tailwind CSS Admin Console UI. |
| `ui/app.js` | Frontend controller for KPIs, orders, batch inventory, B2B businesses, route assignment, and audit logs. |

## Key Capabilities & Code Flow

1. **Operational KPIs (`/dashboard`)**
   - Aggregates total orders, delivered orders, fill rate %, total revenue, B2C vs B2B split, near-expiry batches (expiring within 3 days), open return claims, and pending B2B KYC count.
2. **Catalog Management (`/catalog/products`)**
   - Creates `Product` and `ProductVariant` records with B2C, B2B base, and MRP pricing, tax rate, and cold-chain requirements.
3. **Inventory, FEFO Batches & Cold-Chain QC (`/inventory/batches`, `/inventory/batches/{id}/qc`)**
   - Receives new `BatchLot` stock with manufacture/expiry dates and storage temperature.
   - Allows updating `qc_status` (`passed`, `quarantine`, `blocked`, `expired`) with mandatory reason codes logged to `AuditLog`.
4. **B2B KYC & Credit Governance (`/b2b/businesses`, `/b2b/businesses/{id}/review`)**
   - Approves/rejects B2B KYC and configures `credit_limit`, `credit_days`, or manual credit blocks.
5. **Warehouse Packing & Route Assignment (`/orders/{id}/pack`, `/routes/assign`)**
   - Marks orders as `packed` and assigns confirmed/packed orders to a `Route` and `delivery` rider, creating ordered `RouteStop` records and updating order status to `dispatched`.
6. **Audit Trail (`/audit-logs`)**
   - Exposes immutable `AuditLog` records across all personas.

## Demo Credentials
- **Mobile:** `9000000003` | **OTP:** `1234`
- **UI URL:** `/admin/ui/index.html`
