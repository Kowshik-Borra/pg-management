# PG Connect: Updated Transformation Roadmap (Phases 1 to 10)

This roadmap governs the incremental transformation of PG Connect from an internal management SaaS into a public PG discovery and management platform while keeping all existing Phase 1 to 6 owner, tenant, and super admin features operational at every step.

---

## Phase 1: Existing Project Audit and Documentation (Current Stage)
- **Objective**: Complete repository inspection, security/RLS audit, live test verification, and baseline documentation before changing code or database schemas.
- **Deliverables**:
  - `docs/PROJECT_TRANSFORMATION_AUDIT.md`
  - `docs/PG_CONNECT_REVISED_SRS.md`
  - `docs/UI_UX_DESIGN_SYSTEM.md`
  - `docs/UPDATED_DEVELOPMENT_ROADMAP.md`
- **Exit Gate**: User review and explicit approval before code or migration changes begin.

---

## Phase 2: Architecture Alignment, Security Hardening, and Design System Tokens
- **Objective**: Fix critical audit issues and establish the shared frontend design system without altering public routes yet.
- **Changes**:
  - Separate private expense receipts from public `/uploads` (`ExpenseService` stores receipts in private storage and serves via owner-authenticated `GET /api/v1/expenses/{id}/receipt`).
  - Implement shared CSS tokens, white/neutral surfaces, `#EA580C` / `#C2410C` orange accent, rectangular UI tags/buttons, `prefers-reduced-motion`, custom favicon, and clean page metadata in `frontend/index.html` and `frontend/src/styles.css`.
  - Add Privacy Policy (`/privacy`) and Terms & Conditions (`/terms`) pages and reusable Skeleton/Gallery primitives.
- **Verification**: Existing 43 backend pytest tests + frontend Vitest tests + receipt isolation test confirming unauthenticated HTTP access to expense receipts fails (`401`/`404`).

---

## Phase 3: Database Impact Analysis and Schema Design (Alembic 0007 to 0009)
- **Objective**: Design and apply non-breaking Alembic migrations with full PostgreSQL RLS enforcement.
- **Schema Additions**:
  - `property_listings`: `id`, `owner_id`, `property_id` (unique per property, composite FK to `pg_properties`), `is_published`, `published_at`, `tagline`, `locality`, `food_availability` (`INCLUDED` / `OPTIONAL` / `NOT_AVAILABLE`), `food_monthly_charge` (`NUMERIC(12,2)`), timestamps.
  - `property_amenities`: `id`, `owner_id`, `property_id`, `code`, `label`, `category`, unique `(property_id, code)`.
  - `food_menus` & `food_menu_items`: property-scoped weekly menu header (`is_published`, `notes`) + items (`day_of_week` Monday to Sunday, `meal_type` `BREAKFAST`/`LUNCH`/`SNACKS`/`DINNER`, `item_description`, `diet_type` `VEG`/`NON_VEG`).
  - `booking_inquiries`: `id`, `owner_id`, `property_id`, `visitor_name`, `visitor_phone`, `visitor_email`, `preferred_move_in_date`, `preferred_room_type`, `message`, `status` (`NEW`, `CONTACTED`, `APPROVED`, `REJECTED`, `CONVERTED`), `owner_notes`, `reviewed_by`, `reviewed_at`, `converted_booking_id` (nullable FK to `bookings`), timestamps.
  - **RLS**: Enable + `FORCE` RLS for `PG_OWNER` + `SUPER_ADMIN`, plus explicit `PUBLIC` read policies scoped strictly to published `ACTIVE` listings and a `SECURITY DEFINER` date-aware bed-availability function that never exposes tenant or financial data.
- **Verification**: `alembic upgrade head` and `alembic downgrade` checks + PostgreSQL RLS isolation tests in `pg_connect_test`.

---

## Phase 4: Public Discovery Backend APIs and Owner Listing Management
- **Objective**: Expose safe public endpoints and owner publishing controls.
- **Backend Endpoints**:
  - `GET /api/v1/public/properties` (search by city, locality, PG type, min/max budget, move-in date, room sharing, food availability, paginated).
  - `GET /api/v1/public/properties/featured` & `GET /api/v1/public/properties/recent` (strictly real published records).
  - `GET /api/v1/public/properties/{slug}` (public description, photos, coordinates, room-sharing breakdown, real live available bed count per sharing type, amenities, rules, food summary).
  - `GET/PUT /api/v1/properties/{id}/listing` & `PATCH /api/v1/properties/{id}/listing/publish` (`PG_OWNER`).
- **Verification**: Pytest tests verifying unpublished/draft/archived/unapproved-owner properties return `404` publicly, date-aware availability deducts `RESERVED`/`ACTIVE` allocations accurately, and zero tenant/financial/receipt data leaks.

---

## Phase 5: Public Discovery Frontend, Legal Pages, and Map Integration
- **Objective**: Launch the public-facing PG Connect discovery UI on `/` with route-level code splitting.
- **Frontend Features**:
  - Public layout (`PublicLayout.jsx`) with clean header/footer, mobile navigation, `/privacy`, `/terms`.
  - Public Homepage (`/`) with location, move-in date, budget, PG type search bar, and genuine Featured / Recent listings (or designed empty state).
  - Explore & Search Results page (`/pgs`) with interactive filters and skeleton loading.
  - Property Details page (`/pgs/:slug`) with photo gallery, Leaflet map (when lat/lng exist), room-sharing comparison table, live bed availability, amenities, rules.
  - Owner Portal enhancement: Publish/Unpublish workflow, structured amenities selector, and optional Leaflet map pin picker on property create/edit.
- **Verification**: Vitest + React Testing Library tests for search filters, empty states, public property details rendering without login, and clean Vite production build (`dist/` chunk-split check).

---

## Phase 6: Food Menu Management and Public Display
- **Objective**: Enable owners to manage weekly menus and display them publicly.
- **Changes**:
  - Backend CRUD + publish endpoints under `/api/v1/properties/{id}/food-menu` (`PG_OWNER`) and public read endpoint `GET /api/v1/public/properties/{slug}/food-menu`.
  - Frontend `OwnerFoodMenuPage.jsx` (Monday to Sunday x Breakfast/Lunch/Snacks/Dinner matrix, Veg/Non-Veg toggle, included vs extra charge) + Weekly Food Menu section/page on public Property Details.
- **Verification**: Backend pytest ownership isolation + public visibility tests; frontend Vitest tests for weekly menu editing and visitor view.

---

## Phase 7: Booking Enquiry Workflow (Request-Based Only)
- **Objective**: Implement visitor booking enquiries and owner review/conversion handoff.
- **Changes**:
  - Public `POST /api/v1/public/properties/{slug}/enquiries` with IP + payload anti-spam throttling and honeypot field.
  - Owner endpoints: `GET /api/v1/inquiries`, `PATCH /api/v1/inquiries/{id}` (update status `CONTACTED` / `APPROVED` / `REJECTED` + notes), and explicit prefill handoff to existing `POST /api/v1/bookings` (which enforces bed availability + GiST exclusion constraint cleanly).
  - Frontend booking enquiry form on Property Details + `OwnerInquiriesPage.jsx`.
- **Verification**: Pytest proving enquiries never allocate beds automatically, owner isolation returns `404` cross-owner, rate limit triggers cleanly, and owner conversion still obeys overlapping-allocation prevention; frontend Vitest workflow tests.

---

## Phase 8: Security, Reliability, Operational Completeness, and Analytics
- **Objective**: Complete analytics visuals, harden public/private boundaries, and run full security & concurrency verification.
- **Changes**:
  - Add controlled Chart.js visualizations to `OwnerDashboardPage` / `OwnerReportsPage`.
  - Implement remaining operational endpoints if needed in scope (`complaints` / `notifications` / `announcements`) or explicitly gate unfinished skeletons from production exposure.
  - Add end-to-end integration tests covering: public browse -> enquiry -> owner approve -> register tenant -> booking -> check-in -> availability count decrement on public API -> check-out -> availability count increment -> invoicing/payments.
- **Verification**: Full pytest suite + Vitest suite + Postman/HTTP verification.

---

## Phase 9: Responsive Design, Accessibility, and Cross-Device QA
- **Objective**: Audit every public and authenticated screen across `360px` mobile, tablet, laptop, and desktop viewports.
- **Checklist**:
  - Zero horizontal overflow at `360px`; touch-friendly controls; keyboard navigation across forms, filters, galleries, tables, and modals.
  - Design-system compliance check (no gradients, no pill buttons, no em dashes, no fake metrics, WCAG AA contrast).
  - Browser console clean (zero uncaught errors or 404 assets).

---

## Phase 10: Deployment Preparation and Custom Domain Launch Gate
- **Objective**: Prepare containerization and production checklists without deploying or purchasing domains without approval.
- **Changes**:
  - Production `Dockerfile` (backend and frontend), `docker-compose.yml` (Redis, FastAPI backend, Nginx frontend), `.dockerignore`, reverse-proxy `nginx` routing spec, production environment variable template, PostgreSQL backup/restore runbook, and pre-launch custom-domain checklist.
- **Launch Gate**: Platform stays unpublished/non-production until custom domain DNS, HTTPS, favicon, legal pages, migrations (`0013_notif_complaints_rls`), and all automated + manual QA gates are verified.

---

## Completed Post-Transformation Production Improvements (Migrations `0010` to `0013`)
- **Tenant Onboarding & Navigation**: Empty-state APIs for unlinked tenants (`NOT_LINKED`, `ENQUIRY_PENDING`, `STAY_ACTIVE`, `STAY_COMPLETED`), `Find a PG` (`/pgs`), and `My Enquiries` (`/tenant/enquiries`).
- **User-Linked Enquiries & Claiming**: Authenticated user attribution (`booking_inquiries.user_id`), withdrawal (`PATCH`/`POST`), and single-use claim codes (`0010_user_linked_inquiries`).
- **Multi-Owner Tenancy (`0011_tenant_owner_multi_rel`)**: Replaced global `uq_tenants_user_id` with `UNIQUE (owner_id, user_id)` and updated `app_user_owns_tenant()` RLS policies.
- **Transactional Email (`0012_email_verification_tokens`)**: Verification (`POST /auth/verify-email`, `/verify-email`), resend verification, forgot-password email delivery, and owner-created tenant activation invites via configurable `EmailService` (`memory`, `console`, `smtp`).
- **Complaints & Persistent Notifications (`0013_notif_complaints_rls`)**: Tenant complaint submission and owner `OPEN -> IN_PROGRESS -> RESOLVED -> CLOSED` resolution (`/tenant/complaints`, `/owner/complaints`), plus idempotent persistent notifications (`/notifications`) across domain events.
- **Security Hardening**: Row-locked (`FOR UPDATE`) concurrent refresh token rotation and shared Redis RESP2 sliding-window rate limiting with local fallback.
- **Verified Suites**: Backend Pytest `59 passed` (`pg_connect_test`), Frontend Vitest `21 passed` (`app.test.jsx`), Vite production `dist/` build clean.
