# PG Connect: Project Transformation Audit

**Audit Date:** 2026-12-13
**Scope:** Existing `mainpg` codebase evaluated against the target multi-owner PG discovery and management platform requirements.

---

## 1. Executive Summary and Current Condition

PG Connect is currently a working **private back-office multi-tenant PG management SaaS** (built across Phases 1 to 6 of the previous build plan) with a PostgreSQL 19 Row-Level Security (RLS) database, a FastAPI modular monolith backend, and a React + Vite + Bootstrap 5.3 SPA.

All existing automated checks executed during this audit passed:
- **Backend Pytest (`..\.venv\Scripts\python.exe -m pytest -v`)**: 43 passed, 1 warning in 33.39s against PostgreSQL `pg_connect_test`.
- **Frontend Vitest (`npm test`)**: 7 passed (7) in `frontend/src/__tests__/app.test.jsx` (using mocked `apiClient` responses).
- **Frontend Production Build (`npm run build`)**: Exited with code 0 (131 modules transformed, emitting a Vite >500 kB chunk warning).

However, PG Connect does **not yet** have a public PG discovery website, property publish/unpublish controls (`property_listings`), structured public amenities (`property_amenities`), owner-controlled weekly food menus (`food_menus`, `food_menu_items`), or a visitor request-based booking enquiry workflow (`booking_inquiries`). It also currently has several technical and security gaps that must be resolved before transforming the app into a public-facing platform.

---

## 2. Existing Architecture

### 2.1 Backend Architecture (`backend/app/`)
- **Pattern**: Modular monolith organized as `api (routers) -> services (business rules, isolation, audit) -> repositories (SQLAlchemy queries) -> PostgreSQL`.
- **Entrypoint**: [main.py](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/backend/app/main.py) creates the FastAPI app, registers CORS and `RequestIDMiddleware`, binds exception handlers, includes `api_v1_router` under `/api/v1`, and mounts `/uploads` via `StaticFiles`.
- **CLI**: [cli.py](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/backend/app/cli.py) supports `generate-rent-invoices`, `mark-overdue`, and `create-super-admin`.

### 2.2 Frontend Architecture (`frontend/src/`)
- **Pattern**: Client-rendered SPA with React 19, Vite 6, Bootstrap 5.3.3, React Router 7.1.5, and Axios 1.7.9.
- **State and Auth**: [AuthContext.jsx](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/frontend/src/context/AuthContext.jsx) bootstraps via `/auth/refresh` cookie and `/auth/me`; [client.js](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/frontend/src/api/client.js) keeps the access token in module memory (never in `localStorage` or `sessionStorage`) and performs single-flight `401` refresh retries.
- **UI**: [AppLayout.jsx](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/frontend/src/components/AppLayout.jsx) renders a dark sidebar (`#111827`) and blue active accent (`#2563eb`) exclusively for authenticated portals. There is no public site layout.

### 2.3 Installed Stack and Key Versions
- **Backend** ([requirements.txt](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/backend/requirements.txt)): `fastapi >= 0.115.0`, `sqlalchemy >= 2.0.30`, `alembic >= 1.13.0`, `psycopg[binary] >= 3.2.0`, `pydantic >= 2.7.0`, `pydantic-settings >= 2.3.0`, `PyJWT >= 2.9.0`, `pwdlib[argon2] >= 0.2.1`, `reportlab >= 4.2.0`, `openpyxl >= 3.1.5`, `pytest >= 8.2.0`.
- **Frontend** ([package.json](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/frontend/package.json)): `react ^19.0.0`, `react-dom ^19.0.0`, `react-router-dom ^7.1.5`, `bootstrap ^5.3.3`, `axios ^1.7.9`, `vite ^6.1.0`, `vitest ^3.0.5`, `@testing-library/react ^16.2.0`.
- **Missing requested libraries**: `chart.js` / `react-chartjs-2`, `leaflet` / `react-leaflet`, Dockerfiles / `docker-compose.yml` (infrastructure).

---

## 3. Existing Database Structure

Managed via Alembic revisions `0001` through `0006` in `backend/alembic/versions/`:
1. **Auth (4 tables)**: `users`, `owner_profiles`, `refresh_tokens`, `password_reset_tokens`.
2. **Properties (6 tables)**: `pg_properties`, `property_images`, `buildings`, `floors`, `rooms`, `beds`.
3. **Tenants and Allocations (3 tables)**: `tenants`, `bookings`, `bed_allocations` (protected by `btree_gist` exclusion constraint on `(bed_id, daterange(start_date, end_date, '[)')) WHERE status IN ('RESERVED', 'ACTIVE')`).
4. **Financials (9 tables)**: `rent_invoices`, `rent_payments`, `owner_receipt_counters`, `rent_adjustments`, `payment_allocations`, `payment_refunds`, `deposits`, `deposit_transactions`, `expenses`.
5. **Operations and Auditing (5 tables)**: `complaints`, `complaint_updates`, `announcements`, `notifications`, `audit_logs`.

Total: **27 tables**. Runtime connections run as `pgconnect_app` (`NOSUPERUSER NOBYPASSRLS`) with `ENABLE` + `FORCE ROW LEVEL SECURITY` on owner/tenant tables and transaction-local `set_config(..., is_local => true)` via [rls.py](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/backend/app/database/rls.py).

---

## 4. Existing API Endpoints Inventory (`/api/v1`)

| Module File | Implemented Endpoints | Auth / Role Scope |
|---|---|---|
| `router.py` | `GET /health` | Public |
| `auth.py` | `POST /register`, `/login`, `/refresh`, `/logout`, `/forgot-password`, `/reset-password`, `/tenant/activate`, `GET /me` | Public + Bearer (`get_current_user`) |
| `admin.py` | `GET /admin/dashboard`, `/owners`, `/owners/{id}`, `/properties`, `/users`, `/audit-logs`, `POST /owners/{id}/activate`, `/owners/{id}/suspend` | `SUPER_ADMIN` |
| `dashboard.py` | `GET /dashboard/owner`, `GET /dashboard/tenant`, `GET /dashboard/admin` | Role-scoped (`PG_OWNER`, `TENANT`, `SUPER_ADMIN`) |
| `properties.py` | Property CRUD, `PATCH /{id}/status`, images upload/delete, buildings, floors, rooms, beds, `PATCH /beds/{id}`, `GET /properties/{id}/availability` | `PG_OWNER` only |
| `tenants.py` | `POST/GET /tenants`, `GET/PUT /tenants/{id}`, `GET /tenants/{id}/active-stay`, `GET /tenants/{id}/stays`, `GET /tenants/me/stays` | `PG_OWNER` / `TENANT` (`me/stays`) |
| `bookings.py` | `POST/GET /bookings`, `GET /bookings/me`, `PATCH /bookings/{id}/approve`, `PATCH /bookings/{id}/cancel`, `GET /allocations`, `POST /allocations/{id}/check-in`, `POST /allocations/{id}/check-out` | `PG_OWNER` / `TENANT` (`bookings/me`) |
| `rent.py` | Manual/bulk invoice generation, list/get invoices, adjustments, payments, refunds, PDF receipt, overdue list/mark, `/rent/my-invoices`, `/rent/my-payments` | `PG_OWNER` / `TENANT` (`my-*`, own receipt PDF) |
| `deposits.py` | `POST/GET /deposits`, deductions, refunds (active-stay override flag), transactions ledger, `GET /deposits/me` | `PG_OWNER` / `TENANT` (`/deposits/me`) |
| `expenses.py` | `POST/GET /expenses`, `POST /expenses/{id}/receipt`, `PUT /expenses/{id}`, `POST /expenses/{id}/void` | `PG_OWNER` only |
| `reports.py` | `GET /reports/revenue`, `/reports/expenses`, `/reports/export` (`.xlsx`) | `PG_OWNER` only |
| `complaints.py` | Empty skeleton router (0 endpoints) | Not implemented |
| `notifications.py` | Empty skeleton router (0 endpoints) | Not implemented |

---

## 5. Existing Frontend Pages Inventory

- **Auth & Error Routes**: `LoginPage` (`/login`), `RegisterOwnerPage` (`/register`), `ForgotPasswordPage` (`/forgot-password`), `ResetPasswordPage` (`/reset-password`), `ActivateTenantPage` (`/activate-tenant`), `UnauthorizedPage` (`/401`), `ForbiddenPage` (`/403`), `NotFoundPage` (`/404`). Note: `/` currently redirects unauthenticated visitors straight to `/login`.
- **Super Admin Routes (`/admin/*`)**: `AdminDashboardPage`, `AdminOwnersPage`, `AdminPropertiesPage`, `AdminUsersPage`, `AdminAuditLogsPage`.
- **PG Owner Routes (`/owner/*`)**: `OwnerDashboardPage`, `OwnerPropertiesPage`, `OwnerStructurePage`, `OwnerTenantsPage`, `OwnerBookingsPage`, `OwnerStaysPage`, `OwnerRentPage`, `OwnerDepositsPage`, `OwnerExpensesPage`, `OwnerReportsPage`, `OwnerProfilePage`.
- **Tenant Routes (`/tenant/*`)**: `TenantDashboardPage`, `TenantAccommodationPage`, `TenantActiveStayPage`, `TenantRentReceiptsPage`, `TenantProfilePage`.

---

## 6. Feature Status Assessment

- **Working and Tested (Backend Pytest verified)**:
  - Auth lifecycle (owner registration, login, token rotation, logout, password reset, tenant activation, IP rate limit on login/reset).
  - Multi-owner isolation (`404` on cross-owner queries, spoofed `owner_id` ignored, PostgreSQL RLS isolation, append-only `audit_logs`).
  - Property hierarchy, capacity validation, image magic-byte validation, archive/draft deletion rules.
  - Concurrent booking approval lock (`SELECT ... FOR UPDATE` + GiST exclusion constraint).
  - Prorated rent invoices, idempotent billing, concurrent payment row locking, sequential receipt numbers (`RCP-xxxxxx`), ReportLab PDF receipts, deposit ledger, expenses, Excel export, role dashboards.
- **Working with Unit Mocks Only (Frontend Vitest verified)**:
  - 7 unit tests in `app.test.jsx` pass with mocked `apiClient`, verifying routing, token-refresh interceptor, property error display, booking approve + check-in, and overpayment error handling. Full browser integration against live PostgreSQL + FastAPI has not been automated in E2E tests yet.
- **Partially Implemented / Skeletons**:
  - `complaints.py` / `complaints_service.py` and `notifications.py` / `notifications_service.py` are empty Phase 3 skeletons (tables exist, zero API endpoints or UI).
  - `announcements` has a DB model only (no router, service, or UI).
  - Property map support uses plain decimal `latitude`/`longitude` text inputs instead of Leaflet; reports use tables instead of Chart.js.
- **Missing (Required by New Product Direction)**:
  - Public PG discovery website (`/` homepage, explore, search results, PG details, weekly food menu view, booking enquiry form, legal pages).
  - Public discovery backend APIs + date-aware public bed availability calculation (without exposing tenant/owner private data).
  - Owner publish/unpublish listing workflow (`property_listings`), normalized amenities (`property_amenities`), weekly food menu management (`food_menus`, `food_menu_items`), and booking enquiry management (`booking_inquiries`).

---

## 7. Existing Technical Problems, Security Findings, and Risks

1. **CRITICAL Security Finding: Private Expense Receipts Exposed via `/uploads`**:
   - In [expenses_service.py](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/backend/app/services/expenses_service.py) (lines 67 to 72), receipts are written under `uploads/expenses/{property_id}/{uuid}.{ext}` and served via the unauthenticated `StaticFiles` mount at `/uploads` in [main.py](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/backend/app/main.py) (line 40).
   - Anyone with the URL path can fetch private expense receipts without authentication, violating Section 15. Private receipts must be moved to an authenticated owner-scoped download endpoint (or private directory outside `/uploads`), leaving `/uploads` (or `/public/media`) strictly for published public property photos.
2. **CRITICAL Architectural Conflict: PostgreSQL RLS Blocks Anonymous Public Reads**:
   - `pg_properties`, `property_images`, `rooms`, `beds`, and `bed_allocations` enforce `FORCE ROW LEVEL SECURITY` for `pgconnect_app`. Currently, only `SUPER_ADMIN`, `PG_OWNER`, and linked `TENANT` roles have `SELECT` policies (`0002_rls_policies.py` and `0005`).
   - An anonymous HTTP visitor triggers `app.current_role = ''`, returning zero rows. Implementing public discovery requires an explicit `PUBLIC` transaction-local RLS read policy (or `SECURITY INVOKER` / restricted read policy for `app_current_role() = 'PUBLIC'`) scoped strictly to published, active listings and **never** permitting anonymous reads on `tenants`, `bookings`, `rent_*`, `deposits`, `expenses`, or `audit_logs`. For public bed availability checks, date-overlap evaluation against `bed_allocations` must run inside a tightly controlled, minimal SQL function (`SECURITY DEFINER` returning boolean availability or count only, never exposing `tenant_id` or `monthly_rent` rows).
3. **Mixing Property Lifecycle Status with Public Visibility**:
   - `pg_properties.status` (`DRAFT | ACTIVE | ARCHIVED`) tracks internal operational usability. An owner should be able to operate an `ACTIVE` PG internally (for existing tenants/invoicing) without necessarily publishing it to the public marketplace. Introducing `property_listings` (with `is_published`, headline, monthly rent range cache or computed bounds, food summary, and rules) cleanly decouples internal operations from public publishing.
4. **In-Memory Rate Limiter Limitations (`rate_limit.py`)**:
   - `SlidingWindowRateLimiter` stores state in Python process memory keyed by `request.client.host`. For public booking enquiries (unauthenticated POST), anti-spam protection needs stricter per-IP + per-email/phone throttling, honeypot/validation checks, and documentation on proxy header handling (`Forwarded` / `X-Forwarded-For`) in production.
5. **UI/UX and Branding Gaps**:
   - [index.html](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/frontend/index.html) lacks a favicon, page metadata, and uses an en-dash (`–`) in the title.
   - [styles.css](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/frontend/src/styles.css) uses `#2563eb` blue accent and dark sidebar branding instead of the required clean white surfaces + orange accent design system.
   - Missing Privacy Policy and Terms & Conditions pages.
   - Frontend JS bundle exceeds Vite's 500 kB single-chunk threshold (`531.11 kB`); route-level code splitting (`React.lazy`) should be added during frontend expansion.
6. **Email Validation Edge Case (`EmailStr` vs `.local`)**:
   - Observed during verification: `pydantic.EmailStr` (`email-validator`) rejects `.local` special-use domains with `422`. All documentation/seed references should use valid domain examples (for example `@pgconnect.com`).

---

## 8. Files Requiring Modification vs. New Modules Required

### 8.1 Existing Files to Modify
- **Backend Security and Routing**:
  - `backend/app/main.py` (restrict `/uploads` to public property photos only; move private expense receipts out of public static serving).
  - `backend/app/services/expenses_service.py` + `backend/app/api/v1/endpoints/expenses.py` (store expense receipts in a private folder and add an owner-authenticated receipt download endpoint).
  - `backend/app/database/rls.py` (support safe read-only `PUBLIC` context helper).
  - `backend/app/api/v1/router.py` (mount new `public`, `listings`, `food_menus`, `inquiries` routers).
  - `backend/app/repositories/properties_repository.py` + `backend/app/services/properties_service.py` (share bed availability logic safely with public discovery without duplicating SQL rules).
  - `backend/app/core/config.py` and `.env.example` (enquiry rate limits, domain/CORS settings for launch).
- **Frontend Foundation and Owner Portals**:
  - `frontend/index.html` (favicon, SEO metadata, clean title without en-dashes).
  - `frontend/package.json` (add `chart.js`, `react-chartjs-2`, `leaflet` if approved for map/analytics).
  - `frontend/src/styles.css` (unified design system tokens, white/neutral surfaces, orange accent, no gradients or pill buttons, `prefers-reduced-motion`).
  - `frontend/src/App.jsx` (route `/` to Public Homepage instead of `/login`; add public routes, legal routes, and owner listing/menu/enquiry routes).
  - `frontend/src/components/AppLayout.jsx` (add Owner nav items for Public Listing / Food Menu / Enquiries; match updated design system).
  - `frontend/src/pages/owner/OwnerPropertiesPage.jsx` (add publish/unpublish toggle, structured amenities, and optional Leaflet map pin picker).
  - `frontend/src/pages/owner/OwnerReportsPage.jsx` (add controlled Chart.js visualizations alongside tables).

### 8.2 New Files and Modules Required
- **Database Migrations (Alembic)**:
  - `0007_public_discovery_and_listings.py` (`property_listings`, `property_amenities`, `PUBLIC` RLS read policies, `SECURITY DEFINER` bed availability helper).
  - `0008_food_menus.py` (`food_menus`, `food_menu_items` + RLS policies).
  - `0009_booking_inquiries.py` (`booking_inquiries` + RLS policies).
- **Backend Modules**:
  - Models: `backend/app/models/discovery.py` (or `listing.py`, `food_menu.py`, `inquiry.py`).
  - Schemas, Repositories, Services, Endpoints for:
    - `public` (anonymous property search, property details, availability summary, weekly menu view, enquiry submission).
    - `listings` (owner publish/unpublish, SEO summary, structured amenities/rules).
    - `food_menus` (owner weekly Monday to Sunday menu CRUD & publish).
    - `inquiries` (owner enquiry inbox, review, approve/reject, convert-to-booking prefill handoff).
- **Frontend Modules**:
  - Public layout (`PublicLayout.jsx`), design system primitives (skeleton loaders, gallery, badges without pills, icons/favicon).
  - Public pages: Homepage, Explore/Search Results, Property Details (photos, Leaflet map, room sharing breakdown, live available beds, amenities, weekly food menu, booking enquiry form), Food Menu view, Privacy Policy, Terms & Conditions.
  - Owner pages: `OwnerListingSettingsPage.jsx`, `OwnerFoodMenuPage.jsx`, `OwnerInquiriesPage.jsx`.

---

## 9. Backward-Compatibility Risks

1. **RLS Policy Regression**: Altering RLS functions or policies on `pg_properties`, `beds`, or `bed_allocations` could expose owner records or break existing tests (`test_rls_isolation.py`, `test_isolation_api.py`). Mitigation: keep `OWNER`/`TENANT`/`SUPER_ADMIN` policies unchanged and add isolated `PUBLIC` policies verified by dedicated negative tests.
2. **Existing Upload URLs**: Moving expense receipt storage away from `/uploads` changes `receipt_url` handling for newly uploaded receipts; backward-compatible handling should still serve authorized files safely while blocking unauthenticated access.
3. **Root Route `/` Change**: Redirecting `/` from `/login` to the public homepage affects unauthenticated root navigation; existing Vitest tests and direct links to `/login`, `/owner/*`, `/admin/*`, and `/tenant/*` must continue working unchanged.
4. **Enquiry vs. Booking Confusion**: Allowing `booking_inquiries` to automatically reserve beds would break the GiST exclusion and owner-approval business rules. Enquiries must remain non-allocating leads until the owner explicitly uses the existing `POST /bookings` + `PATCH /bookings/{id}/approve` workflow.
