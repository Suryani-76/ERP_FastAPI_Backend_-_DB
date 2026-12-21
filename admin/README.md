# ERP_Admin_Protal — Admin & Operations Console (`admin/`)

Repository: `https://github.com/Suryani-76/ERP_Admin_Protal`

This module implements the **Admin & Operations** persona for centralized catalog management, FEFO batch & cold-chain QC, B2B KYC & credit governance, warehouse packing, route/rider assignment, and immutable audit log oversight.

---

## Folder Contents

| File | Purpose |
| :--- | :--- |
| `schemas.py` | Pydantic v2 models for admin login, product/variant creation, batch receiving, QC updates, KYC review, and route assignment. |
| `service.py` | Dashboard KPI aggregation (`compute_dashboard_kpis`) and route/stop assignment logic (`assign_orders_to_route`). |
| `router.py` | FastAPI router mounted at `/api/admin/*` enforcing `admin` RBAC role checks. |
| `ui/index.html` | Tailwind CSS Admin Console UI. |
| `ui/app.js` | Frontend controller for KPIs, orders, batch inventory, B2B businesses, route assignment, and audit logs. |

---

## Key Capabilities & API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/admin/auth/login` | Admin OTP login issuing HMAC bearer token |
| `GET` | `/api/admin/dashboard` | Real-time KPIs (orders, fill rate %, revenue, B2C/B2B split, near-expiry batches, open claims, pending KYC) |
| `POST` | `/api/admin/catalog/products` | Create `Product` + `ProductVariant` with B2C/B2B pricing & cold-chain metadata |
| `GET` / `POST` | `/api/admin/inventory/batches` | List FEFO-ordered batches or receive new `BatchLot` stock |
| `PATCH` | `/api/admin/inventory/batches/{id}/qc` | Update batch QC status (`passed`, `quarantine`, `blocked`, `expired`) with audit trail |
| `GET` / `PATCH` | `/api/admin/b2b/businesses` / `/{id}/review` | Review B2B KYC applications and configure credit limits, credit days, or account blocks |
| `GET` / `PATCH` | `/api/admin/orders` / `/{id}/pack` | View all B2C & B2B orders and mark orders as `packed` |
| `GET` / `POST` | `/api/admin/routes` / `/routes/assign` | Assign packed orders to delivery riders (`Route` + `RouteStop`) and transition to `dispatched` |
| `GET` | `/api/admin/audit-logs` | View immutable `AuditLog` trail across all personas |

---

## Running Locally (via Core Repo)

```powershell
docker compose up --build -d
```

- **Admin Console UI:** `http://localhost:8001/admin/ui/index.html`
- **Swagger / OpenAPI Docs:** `http://localhost:8001/docs`
- **Demo Credentials:** Mobile `9000000003` | OTP `1234` (**Priya Nair**)
