# ERP_FastAPI_Backend_-_DB — FastAPI Backend & Database Core

Repository: `https://github.com/Suryani-76/ERP_FastAPI_Backend_-_DB`

A modular **Milk Products B2B & B2C Supply Chain and E-Commerce Platform** built with **FastAPI**, **SQLAlchemy**, **PostgreSQL/SQLite**, and **Tailwind CSS**, organized into **4 separate persona modules** (`b2c/`, `b2b/`, `admin/`, `delivery_partner/`), a **separate `db/` layer**, and a **`shared/`** core.

---

## Architecture & Repository Layout

```text
milk-products-app/
├── main.py                         # FastAPI entry point mounting all 4 persona routers & UIs
├── dev.ps1                         # One-command local dev setup, test & server runner
├── .env.example                    # Environment configuration template
├── Dockerfile                      # Container image for FastAPI service
├── docker-compose.yml              # FastAPI + PostgreSQL 16 local dev stack
├── push-to-github.ps1              # Script to create & push all 5 repos to Suryani-76
├── requirements.txt
│
├── db/                             # Separate Database Layer
│   ├── database.py                 # SQLAlchemy engine & session factory
│   ├── models.py                   # 25+ relational tables (Users, Business, Batches, Orders, POD, Ledger)
│   ├── schema.sql                  # Standalone PostgreSQL DDL script
│   └── seed.py                     # Baseline dairy products, batches, zones & 4 demo users
│
├── shared/                         # Shared Domain Services & Security
│   ├── config.py                   # Cut-off hour, min order, OTP expiry, cold-chain max temp
│   ├── security.py                 # OTP auth, HMAC bearer tokens, RBAC, immutable AuditLog
│   ├── services.py                 # Serviceability check, FEFO batch allocation, contract pricing
│   ├── index.html                  # Portal Switcher landing page
│   └── api.js                      # Shared browser API client
│
├── b2c/                            # Persona 1: B2C Customer App (see b2c/README.md)
├── b2b/                            # Persona 2: B2B Buyer Portal (see b2b/README.md)
├── admin/                          # Persona 3: Admin Console (see admin/README.md)
├── delivery_partner/               # Persona 4: Delivery Partner App (see delivery_partner/README.md)
└── tests/
    └── test_core_flows.py          # End-to-end tests across all 4 personas
```

---

## Core Backend Guarantees

1. **No Bypass Control Principle (`shared/services.py`):** Every B2C and B2B order validates PIN serviceability, slot availability, active product status, FEFO non-expired QC-passed batch stock, tax, and payment/credit before confirmation.
2. **FEFO Cold-Chain Inventory (`db/models.py` + `shared/services.py`):** `allocate_fefo_batch()` selects the earliest-expiring `qc_status="passed"` batch with `expiry_date >= today`. Damaged/leaking returns are quarantined rather than returned to saleable stock.
3. **Role-Based Access Control (`shared/security.py`):** `require_role("b2c" | "b2b" | "admin" | "delivery")` strictly isolates persona endpoints.
4. **Immutable Audit & POD (`db/models.py`):** `AuditLog`, `OrderStatusHistory`, and `ProofOfDelivery` provide an append-only operational trail.

---

## Local Development

### Option 1: PowerShell Dev Script
```powershell
.\dev.ps1 -Port 8001
```

### Option 2: Manual Setup
```powershell
pip install -r requirements.txt
pytest -v
uvicorn main:app --reload --port 8001
```

### Option 3: Docker Compose (FastAPI + PostgreSQL)
```powershell
docker compose up --build
```

- **Portal Switcher:** `http://localhost:8001`
- **Swagger / OpenAPI Docs:** `http://localhost:8001/docs`
