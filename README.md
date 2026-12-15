# PG Connect

Multi-owner Paying Guest (PG) discovery and management SaaS platform built with **FastAPI**, **SQLAlchemy 2.0**, **Alembic**, **PostgreSQL (16+ / 19)**, **React 19**, **Bootstrap 5.3**, **Leaflet**, and **Chart.js**.

**Status:** Pre-Launch / Deployment-Prepared (public launch blocked until custom domain, DNS, and HTTPS are verified; see [DEPLOYMENT_AND_LAUNCH_CHECKLIST.md](docs/DEPLOYMENT_AND_LAUNCH_CHECKLIST.md)).

---

## Core Capabilities

### 1. Public PG Discovery Website (No Login Required)
- **Homepage (`/`)**: Location, move-in date, monthly budget, and PG-type search bar plus real Featured and Recently Published listings (with truthful empty states when zero published listings exist).
- **Explore & Search Results (`/pgs`)**: Keyword, city, locality, PG type (`MENS`, `WOMENS`, `CO_LIVING`), room sharing (`SINGLE`, `DOUBLE`, `TRIPLE`, `SHARED`), rent budget range, food availability, move-in date, and amenity filters with skeleton loading and pagination.
- **Property Details (`/pgs/:slug`)**: Owner-uploaded photo gallery, description, room-sharing rent/deposit/free-bed comparison derived from real PostgreSQL `bed_allocations`, amenities, house rules, Leaflet map location, weekly food menu table, and booking enquiry form.
- **Weekly Food Menu (`/pgs/:slug/food-menu`) & Booking Enquiry (`/pgs/:slug/enquire`)**: Dedicated public views plus legal pages (`/privacy`, `/terms`).

### 2. PG Owner Portal (`/owner/*`)
- **Operations**: Dashboard metrics, Properties (`DRAFT` / `ACTIVE` / `ARCHIVED`, photo uploads, interactive Leaflet map coordinate picker), Buildings -> Floors -> Rooms -> Beds hierarchy, Tenants & activation tokens, Bookings & Stays (`PENDING -> CONFIRMED -> ACTIVE -> CLOSED` with `SELECT ... FOR UPDATE` and GiST double-allocation prevention).
- **Marketplace & Inquiries**: Public Listing publish/unpublish & structured amenities (`/owner/listings`), Monday to Sunday Weekly Food Menu editor (`/owner/food-menu`), and Booking Enquiry inbox (`/owner/inquiries`) with approval/rejection and non-allocating conversion to booking drafts.
- **Operations & Finance**: Resident complaints workflow (`/owner/complaints`, `OPEN -> IN_PROGRESS -> RESOLVED -> CLOSED`), persistent notifications (`/notifications`), prorated monthly rent invoices & bulk generator, partial/full payments, refunds, adjustments, sequential ReportLab PDF receipts, security deposit ledger, private expense receipt storage (`GET /api/v1/expenses/{id}/receipt`), Chart.js revenue trend analytics, and OpenPyXL `.xlsx` exports.

### 3. Super Admin & Tenant Portals
- **Super Admin (`/admin/*`)**: Dashboard stats, approve/suspend PG owners, view properties, list users, audit logs, and notifications (`/notifications`).
- **Tenant (`/tenant/*`)**: Self-registration (`POST /api/v1/auth/register-tenant`) & email verification (`/verify-email`), friendly onboarding dashboard, PG discovery (`/pgs`), tracked & claimable booking enquiries (`/tenant/enquiries`), multi-owner accommodation & stay history, active stay & deposits, rent invoices & downloadable PDF receipts, resident complaints (`/tenant/complaints`), and notifications (`/notifications`).

---

## Project Structure

```text
mainpg/
├── backend/
│   ├── app/
│   │   ├── api/dependencies/auth.py   # AuthenticatedIdentity, get_current_user, require_roles
│   │   ├── api/v1/router.py           # /api/v1 router wiring
│   │   ├── api/v1/endpoints/          # auth, admin, dashboard, public, listings, food_menus,
│   │   │                              # inquiries, properties, tenants, bookings, rent,
│   │   │                              # deposits, expenses, reports, complaints, notifications
│   │   ├── core/                      # config.py, security.py, exceptions.py, rate_limit.py (Redis + fallback)
│   │   ├── database/                  # base.py, connection.py, rls.py (OWNER/TENANT/SUPER_ADMIN/PUBLIC)
│   │   ├── models/                    # auth.py, property.py, tenant.py, finance.py, operations.py, discovery.py
│   │   ├── repositories/              # Scoped SQLAlchemy 2.0 repositories
│   │   ├── schemas/                   # Pydantic v2 envelopes & module DTOs
│   │   ├── services/                  # Business rules, isolation, audit logging, email, notifications
│   │   ├── utils/                     # db_helpers.py, file_upload.py, pdf_receipt.py, excel_export.py
│   │   ├── cli.py                     # CLI: create-super-admin, generate-rent-invoices, mark-overdue
│   │   └── main.py                    # FastAPI app factory, CORS, /health, /uploads/properties
│   ├── alembic/versions/              # Migrations 0001 through 0013 (head: 0013_notif_complaints_rls)
│   ├── tests/                         # PostgreSQL Pytest suite (59 tests)
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── public/favicon.svg
│   ├── src/
│   │   ├── api/client.js              # Axios in-memory access token + 401 single-flight refresh
│   │   ├── components/                # PublicLayout, AppLayout, PropertyCard, PropertyMap, WeeklyMenuGrid,
│   │   │                              # EnquiryForm, RevenueExpenseChart, DataTable, ConfirmModal, FormField, etc.
│   │   ├── context/                   # AuthContext, ToastContext
│   │   ├── pages/                     # public/, auth/, admin/, owner/, tenant/, common/, LegalPages.jsx, ErrorPages.jsx
│   │   ├── __tests__/app.test.jsx     # Vitest + React Testing Library suite (21 tests)
│   │   ├── styles.css                 # Unified design system (white/neutral surfaces + orange accent)
│   │   └── App.jsx                    # Code-split routes + RouteTitleUpdater
│   ├── Dockerfile
│   ├── nginx.conf
│   ├── package.json
│   └── README.md
├── database/
│   ├── schema/                        # Phase 2 baseline SQL scripts (001 - 007)
│   ├── seeds/001_dev_seed.sql
│   └── README.md
├── docs/
│   ├── PROJECT_TRANSFORMATION_AUDIT.md
│   ├── PG_CONNECT_REVISED_SRS.md
│   ├── UI_UX_DESIGN_SYSTEM.md
│   ├── UPDATED_DEVELOPMENT_ROADMAP.md
│   ├── DEPLOYMENT_AND_LAUNCH_CHECKLIST.md
│   └── database-design.md
├── docker-compose.yml
└── .dockerignore
```

---

## Quick Start (Windows CMD)

1. **Configure Environment Files**:
   ```cmd
   copy backend\.env.example backend\.env
   copy frontend\.env.example frontend\.env
   ```
   Fill in PostgreSQL credentials (`pgconnect_app` and `postgres`), `JWT_SECRET_KEY`, optional `REDIS_URL`, and `EMAIL_PROVIDER` (`console`, `smtp`, or `memory`) in `backend\.env`. See [database-design.md](docs/database-design.md) for PostgreSQL setup.

2. **Install Backend Dependencies & Migrate**:
   ```cmd
   cd backend
   ..\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ..\.venv\Scripts\alembic.exe upgrade head
   ```

3. **Create Initial Super Admin**:
   ```cmd
   ..\.venv\Scripts\python.exe -m app.cli create-super-admin --email admin@pgconnect.com --password YourStrongPassword
   ```

4. **Start Backend & Frontend**:
   Backend (from `backend\`):
   ```cmd
   ..\.venv\Scripts\uvicorn.exe app.main:app --reload
   ```
   Frontend (from `frontend\`):
   ```cmd
   npm install
   npm run dev
   ```

---

## Running Tests & Builds

- **Backend Pytest** (from `backend\`, requires PostgreSQL `pg_connect_test`):
  ```cmd
  ..\.venv\Scripts\python.exe -m pytest -v
  ```
- **Frontend Vitest & Vite Build** (from `frontend\`):
  ```cmd
  npm test
  npm run build
  ```
