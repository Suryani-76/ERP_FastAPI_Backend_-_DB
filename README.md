# ERP_FastAPI_Backend_-_DB — PureDairy Platform (v2.0 Core & Edge)

Repository: `https://github.com/Suryani-76/ERP_FastAPI_Backend_-_DB`

A modular **Milk Products B2B & B2C Supply Chain and E-Commerce Platform** built with **FastAPI**, **SQLAlchemy 2.0**, **PostgreSQL 16 / SQLite**, and **Tailwind CSS**, structured with a **framework-free `domain/` package**, a **FastAPI `/edge` API layer**, **4 isolated persona modules** (`b2c/`, `b2b/`, `admin/`, `delivery_partner/`), a **`shared/`** core, and a dedicated **`db/`** layer.

---

## Architecture & Repository Layout

```text
milk-products-app/
├── main.py                         # FastAPI entry point (RFC 7807 problem+json, /edge + 4 persona routers & UIs)
├── domain/                         # Pure Domain Rules (zero framework imports)
│   └── rules.py                    # IST cut-off resolver, 30-day subscription preview, pricing/tax calculations
├── edge/                           # FastAPI Edge API (/edge/*)
│   └── router.py                   # High-throughput reads, hot-path checkout validate, SSE tracking, Razorpay webhooks
├── db/                             # Database Layer (see db/README.md)
│   ├── README.md                   # DB structure, table creation & per-portal models guide
│   ├── __init__.py                 # Package exports (Base, engine, get_db, init_db)
│   ├── database.py                 # SQLAlchemy engine & session factory (PostgreSQL / SQLite)
│   ├── models.py                   # 40 relational tables (Users, B2B, FEFO Batches, Wallet Ledger, Outbox, Approvals, POD, Flows)
│   ├── schema.sql                  # Standalone PostgreSQL DDL script
│   └── seed.py                     # Baseline dairy catalog, FEFO batches, zones & 4 demo personas
├── shared/                         # Shared Security, Idempotency, Outbox & UI Client
│   ├── config.py                   # Cut-off hour (IST), min order, cold-chain max temp, B2B approval threshold
│   ├── security.py                 # OTP auth, HMAC bearer tokens, RBAC, immutable AuditLog
│   ├── services.py                 # Serviceability, FEFO batch allocation, contract pricing, wallet ledger, outbox
│   ├── index.html                  # Portal Switcher landing page
│   └── api.js                      # Shared browser API client with Idempotency-Key & problem+json support
├── b2c/                            # Persona 1: B2C Customer App (https://github.com/Suryani-76/ERP_B2C)
├── b2b/                            # Persona 2: B2B Buyer Portal (https://github.com/Suryani-76/ERP_B2B)
├── admin/                          # Persona 3: Admin Console (https://github.com/Suryani-76/ERP_Admin_Protal)
├── delivery_partner/               # Persona 4: Delivery Partner App (https://github.com/Suryani-76/ERP_Delivery_Protal)
├── tests/
│   └── test_core_flows.py          # End-to-end tests covering all 4 personas + v2.0 Edge, B2C & B2B flows
├── Dockerfile                      # Python 3.12 container image
├── docker-compose.yml              # FastAPI + PostgreSQL 16 (with healthcheck)
├── dev.ps1                         # Local setup, test & server runner
└── push-to-github.ps1              # Multi-repo publisher for all 5 GitHub repos
```

---

## Core Architectural Guarantees (v2.0)

1. **No Bypass Control Pipeline (`/edge/checkout/validate` + `shared/services.py`):** Every order validates PIN serviceability, slot, active SKU, FEFO non-expired QC-passed stock, tax, and payment/credit before confirmation.
2. **Strict B2C / B2B Isolation:** `b2c/` and `b2b/` share `domain/` and `shared/` but never import each other.
3. **Append-Only Ledgers & Transactional Outbox (`db/models.py`):** `WalletTransaction`, `OutboxEvent`, `OrderStatusHistory`, `ProofOfDelivery`, and `AuditLog` are append-only; write commands support `Idempotency-Key`.
4. **RFC 7807 `application/problem+json` Errors (`main.py`):** Standardized error responses across all `/api` and `/edge` endpoints.
5. **FEFO Cold-Chain Inventory:** `allocate_fefo_batch()` picks the earliest-expiring `qc_status="passed"` batch; damaged/leaking deliveries quarantine batches automatically.

---

## Running Locally

### Option 1: Docker Compose (Recommended — FastAPI + PostgreSQL 16)
```powershell
docker compose up --build -d
docker compose exec -T api pytest -v
```

### Option 2: Local Python Virtual Environment (SQLite)
```powershell
.\dev.ps1 -Port 8001
```

---

## URLs & Demo Accounts (OTP: `1234`)

- **Portal Switcher:** `http://localhost:8001`
- **B2C Customer App:** `http://localhost:8001/b2c/ui/index.html` (`9000000001`)
- **B2B Buyer Portal:** `http://localhost:8001/b2b/ui/index.html` (`9000000002`)
- **Admin Console:** `http://localhost:8001/admin/ui/index.html` (`9000000003`)
- **Delivery Partner App:** `http://localhost:8001/delivery_partner/ui/index.html` (`9000000004`)
- **Swagger / OpenAPI Docs:** `http://localhost:8001/docs`
