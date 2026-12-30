# Database Layer (`db/`)

Repository: `https://github.com/Suryani-76/ERP_FastAPI_Backend_-_DB`

Centralized **SQLAlchemy 2.0** database layer shared across all 4 persona modules (`b2c/`, `b2b/`, `admin/`, `delivery_partner/`). Defaults to local **SQLite** (`milk_app.db`) for zero-config development and connects to **PostgreSQL 16** via `DATABASE_URL` in Docker/production.

---

## Folder Contents

| File | Purpose |
| :--- | :--- |
| `__init__.py` | Exports `Base`, `SessionLocal`, `engine`, `get_db`, and `init_db`. |
| `database.py` | SQLAlchemy engine creation, SQLite `PRAGMA foreign_keys=ON`, scoped `get_db()` dependency, and `init_db()` (`Base.metadata.create_all`). |
| `models.py` | **40 relational ORM models** covering Identity, Zones, B2B KYC/Credit, Catalog/Pricing, FEFO Cold-Chain Inventory, Orders/Subscriptions, Payments/Invoices/Ledger, Wallet Ledger, Transactional Outbox, Idempotency, Webhook Inbox, B2B Approvals/Templates/Quotations/Bulk Requests/Credit Notes/Cancellations, Reverse Pickups, Routes/POD, Claims, and Audit Logs. |
| `schema.sql` | Standalone PostgreSQL DDL script mounted into Postgres on fresh Docker startup (`01-schema.sql`). |
| `seed.py` | Idempotent seed script creating 4 demo persona users (`9000000001`–`9000000004`, OTP `1234`), Bengaluru delivery zones, *Hotel Sunrise* B2B account, dairy catalog, contract price list, and initial FEFO batches. |

---

## Adding New Tables

1. Add a SQLAlchemy model class inheriting from `Base` in `db/models.py` (it is created automatically on startup by `init_db()`).
2. Add the matching `CREATE TABLE ...;` statement to `db/schema.sql` for fresh PostgreSQL Docker setups.

### Optional: Per-Portal `models.py` Pattern (Avoids Merge Conflicts)
Each portal repository can also define its own `models.py` (e.g., `b2c/models.py`, `b2b/models.py`, `admin/models.py`, `delivery_partner/models.py`) inheriting from the shared `Base`:
```python
from db.database import Base
```
Import each portal's `models` inside `init_db()` in `db/database.py` before `Base.metadata.create_all(bind=engine)` so all tables merge into the single common database. Keep shared core tables (`User`, `Order`, `Product`, `BatchLot`) in `db/models.py`.

---

## Running with PostgreSQL (Docker)

```powershell
docker compose up --build -d
```
