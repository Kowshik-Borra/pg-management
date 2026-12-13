# PG Connect

Multi-tenant Paying Guest (PG) Management SaaS platform built with **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, **PostgreSQL (16+ / 19)**, and **React (Vite + Bootstrap 5.3)**.

**Implemented Scope (Phases 1–6):**
- **Phase 2 – PostgreSQL Database & RLS**: Shared PostgreSQL schema with composite foreign keys, GiST overlapping-allocation exclusion, immutable deposit/audit ledgers, and `FORCE` Row-Level Security (`pgconnect_app`).
- **Phase 3 – Backend Foundation**: FastAPI app factory, Argon2id + short-lived JWT + rotating hashed refresh tokens (`HttpOnly` cookie support), RBAC (`SUPER_ADMIN`, `PG_OWNER`, `TENANT`), multi-owner isolation (`404` on cross-owner lookups), audit logging, and Super Admin APIs.
- **Phase 4 – Properties, Hierarchy, Tenants & Bookings**: Property CRUD/lifecycle (`DRAFT`/`ACTIVE`/`ARCHIVED`), validated image uploads, Building -> Floor -> Room -> Bed hierarchy, date-aware availability, owner-registered tenant profiles & activation flow, and concurrency-safe booking -> reservation -> check-in -> check-out state machine.
- **Phase 5 – Financial Management**: Prorated monthly rent invoices, idempotent bulk monthly generator + CLI, transaction-safe payments/refunds/adjustments (`FOR UPDATE`), atomic sequential per-owner receipt numbers + ReportLab PDF receipts, security deposit ledger, expenses with receipt uploads/soft-void, and revenue/profitability reports with OpenPyXL `.xlsx` export.
- **Phase 6 – Frontend & Dashboards**: Role-specific dashboards (`GET /api/v1/dashboard/owner`, `/tenant`, `/admin`) and a responsive Bootstrap 5.3 React SPA supporting Super Admin, PG Owner, and Tenant portals. *(Charts, map picker, complaints UI, and announcements UI are planned for Phase 7.)*

---

## Project Structure

```text
mainpg/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── dependencies/auth.py   # AuthenticatedIdentity, get_current_user, require_roles
│   │   │   └── v1/
│   │   │       ├── router.py          # /api/v1 router wiring
│   │   │       └── endpoints/         # auth, admin, dashboard, properties, tenants,
│   │   │                              # bookings, rent, deposits, expenses, reports,
│   │   │                              # complaints & notifications (skeletons)
│   │   ├── core/                      # config.py, security.py, exceptions.py, rate_limit.py
│   │   ├── database/                  # base.py, connection.py, rls.py
│   │   ├── models/                    # auth.py, property.py, tenant.py, finance.py, operations.py
│   │   ├── repositories/              # Scoped SQLAlchemy 2.0 repositories
│   │   ├── schemas/                   # Pydantic v2 request/response models & ApiResponse envelope
│   │   ├── services/                  # Business rules, isolation, audit logging
│   │   ├── utils/                     # db_helpers.py, file_upload.py, pdf_receipt.py, excel_export.py
│   │   ├── cli.py                     # CLI for create-super-admin, billing, overdue marking
│   │   └── main.py                    # FastAPI app factory, CORS, /health, /uploads
│   ├── alembic/versions/              # Migrations 0001 through 0006
│   ├── tests/                         # PostgreSQL Pytest suite (43 tests across Phases 2–6)
│   ├── requirements.txt
│   ├── pytest.ini
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/client.js              # Axios instance, in-memory token, 401 refresh-once interceptor
│   │   ├── components/                # AppLayout, ProtectedRoute, DataTable, ConfirmModal, FormField, etc.
│   │   ├── context/                   # AuthContext, ToastContext
│   │   ├── pages/                     # auth/, admin/, owner/, tenant/, ErrorPages.jsx
│   │   ├── __tests__/app.test.jsx     # Vitest + React Testing Library suite
│   │   └── App.jsx                    # Role-protected routes & redirects
│   ├── package.json
│   ├── vite.config.js
│   ├── .env.example
│   └── README.md
├── database/
│   ├── schema/                        # Phase 2 baseline SQL scripts (001 - 007)
│   ├── seeds/001_dev_seed.sql
│   └── README.md
└── docs/
    └── database-design.md             # Database architecture, 27-table catalog, migrations & RLS guide
```

---

## Quick Start (Windows CMD)

### 1. Database & Environment Setup
See [docs/database-design.md](docs/database-design.md) for PostgreSQL role (`pgconnect_app`) and database (`pg_connect`, `pg_connect_test`) creation.

Configure environment files:
```cmd
copy backend\.env.example backend\.env
copy frontend\.env.example frontend\.env
```
Update `backend\.env` with your PostgreSQL passwords and `JWT_SECRET_KEY`.

### 2. Backend Setup & Migrations
```cmd
cd backend
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\.venv\Scripts\alembic.exe upgrade head
```

### 3. Create a Super Admin Account
Seed your initial `SUPER_ADMIN` user using the CLI:
```cmd
..\.venv\Scripts\python.exe -m app.cli create-super-admin --email admin@pgconnect.com --password YourStrongPassword
```

Other billing CLI commands (for scheduled jobs / Phase 7):
```cmd
..\.venv\Scripts\python.exe -m app.cli generate-rent-invoices --month 2026-05
..\.venv\Scripts\python.exe -m app.cli mark-overdue
```

### 4. Run Backend & Frontend
Backend (from `backend/`):
```cmd
..\.venv\Scripts\uvicorn.exe app.main:app --reload
```
OpenAPI docs are served at `http://localhost:8000/docs`.

Frontend (from `frontend/`):
```cmd
npm install
npm run dev
```
The frontend dev server runs at `http://localhost:5173`.

---

## Role Flows & Security Highlights
- **Roles**: `SUPER_ADMIN`, `PG_OWNER`, `TENANT` only.
- **Owner Onboarding**: Owners register at `/register` (`PG_OWNER`, `PENDING` when `OWNER_APPROVAL_REQUIRED=true`) and must be approved by `SUPER_ADMIN` before logging in or managing properties.
- **Tenant Onboarding**: Tenants cannot self-register. A `PG_OWNER` registers the tenant profile (`POST /api/v1/tenants`) to generate a single-use `TENANT_ACTIVATION` token (72h TTL); the tenant activates and sets a password at `/activate-tenant`.
- **Token Storage**: The frontend stores the short-lived JWT access token strictly **in memory** (`src/api/client.js`, never `localStorage`/`sessionStorage`) and uses the `HttpOnly` `pgc_refresh_token` cookie for rotation on `401`.
- **Identity PII**: Only document type, last 4 characters (`id_proof_last4`), and optional document reference (`id_proof_doc_ref`) are stored — never full Aadhaar or PAN numbers.

---

## Running Tests & Production Build

**Backend Pytest** (requires PostgreSQL `pg_connect_test`, from `backend/`):
```cmd
..\.venv\Scripts\python.exe -m pytest -v
```

**Frontend Tests & Build** (from `frontend/`):
```cmd
npm test
npm run build
```
