# PG Connect: Revised Software Requirements Specification (SRS)

**Version:** 2.0 (Public Discovery + Multi-Owner PG Management Platform)
**Date:** 2026-12-13

---

## 1. Product Vision and Scope

PG Connect is a multi-owner Paying Guest (PG) discovery and management platform serving two connected audiences:
1. **Accommodation Seekers (Public Visitors)**: Browse genuine, owner-published PG properties without logging in, compare room-sharing options, view real database-backed bed availability and weekly food menus, and submit request-based booking enquiries.
2. **PG Operators and Residents (Authenticated Portals)**: Approved **PG Owners** manage their properties, public listings, weekly menus, enquiries, room/bed inventory, tenants, bookings, stays, rent invoices, payments, deposits, expenses, and financial reports. **Tenants** view their stay, invoices, and PDF receipts. **Super Admins** govern owner onboarding, compliance, and platform audit logs.

All existing Phase 1 to 6 owner, tenant, and super admin management workflows remain intact.

---

## 2. User Roles and Access Model

Exactly three authenticated application roles exist (`SUPER_ADMIN`, `PG_OWNER`, `TENANT`), plus anonymous public visitors:

| Actor | Auth Required | Capabilities & Strict Boundaries |
|---|---|---|
| **Public Visitor** | No | Browse published PG listings, filter search, inspect property details, view live bed availability counts by room/sharing type, view weekly food menus, submit booking enquiries, view Privacy Policy and Terms. Zero access to tenant details, invoices, expenses, or private receipts. |
| **PG Owner (`PG_OWNER`)** | Yes (JWT + Approved profile) | All existing management capabilities plus: publish/unpublish properties (`property_listings`), manage amenities and rules, configure weekly food menus, review/contact/approve/reject booking enquiries, and convert agreed enquiries into bookings via the existing booking state machine. Strictly isolated to own `owner_id`. |
| **Tenant (`TENANT`)** | Yes (JWT + Owner-activated profile) | View own stays, bookings, invoices, payments, PDF receipts, and deposit ledger. Blocked (`403`) from owner and admin routes. |
| **Super Admin (`SUPER_ADMIN`)** | Yes (JWT) | Approve/suspend PG owners, view platform properties/users/audit logs and admin dashboard metrics. |

---

## 3. Functional Requirements

### 3.1 Public PG Discovery Website
- **FR-PUB-01 (No Login Required)**: Homepage (`/`), Explore (`/pgs`), Search Results, Property Details (`/pgs/:slug`), Weekly Food Menu section/view, Privacy Policy (`/privacy`), and Terms & Conditions (`/terms`) must load cleanly without authentication.
- **FR-PUB-02 (Search and Filtering)**:
  - Filter by **city** and **locality / search text**.
  - Filter by **PG type** (`MENS` / Boys, `WOMENS` / Girls, `CO_LIVING`).
  - Filter by **monthly budget** (minimum / maximum monthly bed rent).
  - Filter by **desired move-in date** (checks actual date-aware bed availability) and optional **room sharing type** (`SINGLE`, `DOUBLE`, `TRIPLE`, `SHARED`).
  - Filter by **food availability** (`INCLUDED`, `OPTIONAL`, `NOT_AVAILABLE` / `VEG`, `NON_VEG`).
- **FR-PUB-03 (Truthful Empty and Featured States)**:
  - Homepage featured and recently added sections display **only** real published properties (`is_published = true`, `status = 'ACTIVE'`, owner `approval_status = 'APPROVED'`).
  - When zero published listings match or exist, display clean, informative empty states. Fabricated listings, fake ratings, or dummy counters are strictly prohibited.
- **FR-PUB-04 (Search Result Card Content)**:
  - Property primary photo (or clean placeholder state if owner uploaded none), property name, city/locality, starting monthly rent (`NUMERIC(12,2)` INR), available sharing options, real available-bed count, food availability indicator, and top amenities.
- **FR-PUB-05 (Property Details Page)**:
  - Property description, full photo gallery of owner-uploaded photos, address, interactive Leaflet map (when valid `latitude`/`longitude` exist), room-sharing breakdown (rent, deposit, available beds per room/type), structured facilities/amenities, food service summary and weekly menu, house rules, and booking enquiry form.

### 3.2 Real-Time Bed Availability Engine
- **FR-AVAIL-01 (Single Source of Truth)**: Available bed counts shown on public search results and property detail pages must be computed exclusively from `beds`, `rooms`, and `bed_allocations` (`RESERVED` and `ACTIVE` allocations with `[start_date, end_date)` date overlap checks).
- **FR-AVAIL-02 (No Manual Bed Count Overrides)**: Owners cannot enter an arbitrary available bed count for public marketing; only physical active beds excluding `MAINTENANCE` and overlapping allocations count as available.
- **FR-AVAIL-03 (Public Privacy Boundary)**: Public availability DTOs may expose aggregated counts and per-sharing-type starting rent/bed counts, but must never expose `tenant_id`, tenant names, phone numbers, allocation IDs, or invoice/payment data.

### 3.3 Public Listing Management (PG Owner)
- **FR-LIST-01**: Only properties owned by an `APPROVED` owner with `status = 'ACTIVE'` and at least one active non-maintenance bed can be published.
- **FR-LIST-02**: Owners can publish and unpublish a property explicitly (`property_listings.is_published`) without disturbing ongoing tenancies (`ACTIVE` properties continue supporting invoicing, payments, and stays while unpublished).
- **FR-LIST-03**: Owners can manage structured amenities (`property_amenities`), house rules, food availability mode, short tagline/summary, locality, and optional map coordinates.

### 3.4 Weekly Food Menu Management (PG Owner + Public View)
- **FR-FOOD-01**: Owners can configure a weekly menu per property covering Monday through Sunday and four meal slots (`BREAKFAST`, `LUNCH`, `SNACKS`, `DINNER`).
- **FR-FOOD-02**: Each menu item supports dish/menu description and dietary classification (`VEG`, `NON_VEG`, `EGG` or `VEG`/`NON_VEG` flags).
- **FR-FOOD-03**: The property-level food configuration records whether food is included in rent, available at an extra monthly charge (`NUMERIC(12,2)`), or not provided, plus publishing status (`is_published`).
- **FR-FOOD-04**: Public property details display the published weekly food menu cleanly by day and meal slot.

### 3.5 Request-Based Booking Enquiry Workflow
- **FR-ENQ-01 (Submission)**: Any public visitor can submit a booking enquiry on a published property providing name, phone, optional email, preferred move-in date, preferred room/sharing type, occupancy count (1 bed or note), and message.
- **FR-ENQ-02 (No Automatic Allocation)**: Submitting or approving an enquiry creates a `booking_inquiries` record (`NEW` -> `CONTACTED` -> `APPROVED` / `REJECTED` / `CONVERTED` / `EXPIRED`) and **never** creates a `bookings` reservation or `bed_allocations` row automatically.
- **FR-ENQ-03 (Owner Review and Conversion)**:
  1. Owner views incoming enquiries scoped strictly to their `owner_id`.
  2. Owner updates status (`CONTACTED`, `APPROVED`, `REJECTED`) with optional internal response notes.
  3. After contacting the visitor and agreeing on terms, the owner registers/links the tenant and creates a formal booking (`POST /api/v1/bookings`) -> `PATCH /bookings/{id}/approve` (locking bed row `FOR UPDATE` + PostgreSQL GiST overlap check) -> `POST /allocations/{id}/check-in`.
- **FR-ENQ-04 (Anti-Spam)**: Public `POST /api/v1/public/enquiries` must enforce rate limiting, strict Pydantic input validation, and honeypot/duplicate throttling.

### 3.6 Preserved Management and Legal Modules
- **FR-LEGAL-01**: Dedicated `/privacy` (Privacy Policy) and `/terms` (Terms and Conditions) pages accessible from the public footer and auth forms, containing factual platform policies without fabricated legal certifications.
- **FR-PRESERVE-01**: All Phase 3 to 6 owner, tenant, and super admin routes, financial transactions, PDF receipts, deposit ledgers, and `.xlsx` exports must remain 100% backward-compatible.

---

## 4. Non-Functional Requirements

### 4.1 Security and Data Privacy
- **NFR-SEC-01**: Private expense receipts must be served only through an authenticated `PG_OWNER`-scoped endpoint checking `owner_id`, never through the public `/uploads` static directory.
- **NFR-SEC-02**: Public endpoints run under a strictly scoped read-only database context (`PUBLIC`) enforced by PostgreSQL RLS; public queries must never read `tenants`, `users`, `rent_*`, `deposits`, `expenses`, or `audit_logs`.
- **NFR-SEC-03**: Continue storing only document type, last 4 characters, and optional doc reference for tenant identity metadata.
- **NFR-SEC-04**: Zero secrets or DB credentials in frontend bundles or repository source files.

### 4.2 Performance, Accessibility, and Responsiveness
- **NFR-UI-01**: Mobile-first responsive support from `360px` viewports through desktop (`>= 1200px`).
- **NFR-UI-02**: Semantic HTML (`header`, `nav`, `main`, `footer`, `section`), visible focus states, explicit `<label htmlFor>` associations, keyboard-operable modals/dropdowns, and WCAG AA contrast compliance (especially on orange-accent buttons and badges).
- **NFR-UI-03**: Respect `@media (prefers-reduced-motion: reduce)` on all UI transitions.
- **NFR-PERF-01**: Route-based code splitting (`React.lazy`) so initial public page loads stay lean.

### 4.3 Launch and Domain Governance
- **NFR-LAUNCH-01**: System remains in staging/pre-launch state until a custom domain is connected, DNS and HTTPS are verified, favicon and legal pages are active, and all critical tests pass.
