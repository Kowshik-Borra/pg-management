# PG Connect: PostgreSQL Database Design & Operations Guide

## 1. Overview
PG Connect is a multi-tenant Paying Guest (PG) Management SaaS platform built on **PostgreSQL (16+ / 19)**, **SQLAlchemy 2.0**, **Alembic**, and **FastAPI**. All PG owners share one database and schema (`public`), with strict tenant isolation enforced at **two independent layers**:
1. **Structural Integrity (Composite Foreign Keys)**: Child tables carry `(owner_id, property_id)` or `(owner_id, tenant_id)` and reference parent composite unique keys, making cross-owner linking impossible even at the SQL level.
2. **Row-Level Security (PostgreSQL RLS)**: Enabled and `FORCE`d on all owner/tenant-scoped tables, evaluated against transaction-local session settings via the non-superuser role (`pgconnect_app`).

---

## 2. Database Setup Instructions (Windows CMD)

1. Connect to PostgreSQL as `postgres`:
   ```cmd
   "C:\Program Files\PostgreSQL\19\bin\psql.exe" -U postgres
   ```
2. Create the non-superuser application role and both databases:
   ```sql
   CREATE ROLE pgconnect_app WITH LOGIN PASSWORD 'YourStrongAppPassword' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
   CREATE DATABASE pg_connect OWNER postgres;
   CREATE DATABASE pg_connect_test OWNER postgres;
   \q
   ```
3. Configure `backend\.env` from `backend\.env.example`:
   ```cmd
   copy backend\.env.example backend\.env
   ```
   Fill in your `pgconnect_app` password for `DATABASE_URL` / `TEST_DATABASE_URL` and your `postgres` password for `MIGRATION_DATABASE_URL` / `TEST_MIGRATION_DATABASE_URL`.

---

## 3. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    users ||--o| owner_profiles : "has owner profile"
    users ||--o| tenants : "linked account"
    users ||--o{ refresh_tokens : "issues"
    users ||--o{ password_reset_tokens : "resets or activates"
    users ||--o{ notifications : "receives"
    users ||--o{ audit_logs : "acts"

    owner_profiles ||--o{ pg_properties : "owns"
    owner_profiles ||--o{ tenants : "registers"
    owner_profiles ||--o| owner_receipt_counters : "sequential receipts"

    pg_properties ||--o{ property_images : "displays"
    pg_properties ||--o{ buildings : "contains"
    pg_properties ||--o{ expenses : "incurs"
    pg_properties ||--o{ announcements : "publishes"
    buildings ||--o{ floors : "contains"
    floors ||--o{ rooms : "contains"
    rooms ||--o{ beds : "contains"

    tenants ||--o{ bookings : "requests"
    pg_properties ||--o{ bookings : "receives"
    bookings ||--o{ bed_allocations : "approved creates"
    beds ||--o{ bed_allocations : "assigned via GiST"
    tenants ||--o{ bed_allocations : "occupies"

    bed_allocations ||--o{ rent_invoices : "bills"
    bed_allocations ||--o| deposits : "secures"
    rent_invoices ||--o{ rent_adjustments : "adjusts"
    rent_payments ||--o{ payment_allocations : "distributes"
    rent_invoices ||--o{ payment_allocations : "settled by"
    rent_payments ||--o{ payment_refunds : "refunds"
    deposits ||--o{ deposit_transactions : "ledger"

    tenants ||--o{ complaints : "files"
    pg_properties ||--o{ complaints : "receives"
    complaints ||--o{ complaint_updates : "tracks history"
```

---

## 4. Table Catalog (32 Tables through Migration 0013)

### Authentication (Tables 1–4)
| # | Table | Purpose | Key Constraints & Phase Updates |
|---|---|---|---|
| 1 | `users` | Login identities (`SUPER_ADMIN`, `PG_OWNER`, `TENANT`) | `CHECK (role IN ...)`, `CHECK (status IN ('PENDING','ACTIVE','SUSPENDED'))` (0003), `UNIQUE INDEX` on `LOWER(email)` |
| 2 | `owner_profiles` | Owner KYC & admin approval state | `UNIQUE (user_id)`, `CHECK (approval_status IN ...)` |
| 3 | `refresh_tokens` | Hashed refresh token rotation/revocation | `UNIQUE (token_hash)`, `CHECK (expires_at > created_at)` |
| 4 | `password_reset_tokens` | Single-use `PASSWORD_RESET`, `TENANT_ACTIVATION`, and `EMAIL_VERIFICATION` tokens | `UNIQUE (token_hash)`, `user_id` nullable & `tenant_id` + `purpose` added (`0003`/`0012`) |

### Property Hierarchy (Tables 5–10)
| # | Table | Purpose | Key Constraints & Phase Updates |
|---|---|---|---|
| 5 | `pg_properties` | Properties owned by approved owners | `status` (`DRAFT`/`ACTIVE`/`ARCHIVED`), `UNIQUE (owner_id, lower(name))`, `lat/lng` pair CHECK (`0005`), trigger requires `APPROVED` owner |
| 6 | `property_images` | Property photos | Composite FK `(property_id, owner_id)`, partial unique index for 1 primary image |
| 7 | `buildings` | Blocks within a property | `UNIQUE (property_id, name)`, composite FK `(property_id, owner_id)` |
| 8 | `floors` | Floors within a building | `UNIQUE (building_id, floor_number)`, composite FK to `buildings` |
| 9 | `rooms` | Rooms on a floor | `UNIQUE (floor_id, room_number)`, `CHECK (capacity > 0)`, `CHECK (monthly_rent >= 0)` |
| 10 | `beds` | Individual beds inside a room | `UNIQUE (room_id, bed_number)`, `CHECK (monthly_rent >= 0)` |

### Tenant & Allocation Lifecycle (Tables 11–13)
| # | Table | Purpose | Key Constraints & Phase Updates |
|---|---|---|---|
| 11 | `tenants` | Owner-registered tenant profiles (`user_id` nullable) | Identity metadata (`id_proof_type`, `id_proof_last4`, `id_proof_doc_ref`); `UNIQUE (owner_id, phone)`, `UNIQUE (owner_id, lower(email))`, `UNIQUE (owner_id, user_id)` (`0011`) allowing one user across multiple owners |
| 12 | `bookings` | Stay requests prior to allocation | Supports `PENDING`, `CONFIRMED`/`APPROVED`, `REJECTED`, `CANCELLED` (`0005`); composite FKs to property/tenant/room/bed |
| 13 | `bed_allocations` | Reservations & active stays | `btree_gist` exclusion on `(bed_id, daterange(start_date, end_date, '[)')) WHERE status IN ('RESERVED', 'ACTIVE')`; supports `CLOSED`/`CHECKED_OUT` (`0005`); `fn_validate_allocation_booking()` & `end_date >= start_date` |

### Financial Management (Tables 14–22)
| # | Table | Purpose | Key Constraints & Phase Updates |
|---|---|---|---|
| 14 | `rent_invoices` | Period invoices per allocation | `billing_month` (populated via trigger `trg_rent_invoices_billing_month`, unique non-cancelled `(allocation_id, billing_month)` in `0006`), `PENDING`/`PARTIAL`/`ISSUED`/`PAID`/`OVERDUE`/`CANCELLED`/`VOID`, generated `balance_due = amount_due - amount_paid` |
| 15 | `rent_payments` | Tenant payments (`NUMERIC(12,2)`) | `receipt_number` (`UNIQUE (owner_id, receipt_number)`), blocks `DELETE` of completed/settled payments; voiding reverses allocations |
| 16 | `owner_receipt_counters` | Per-owner sequential receipt counter (`0006`) | Atomic `fn_next_receipt_number(owner_id)` returns `RCP-000001`, concurrency-safe |
| 17 | `rent_adjustments` | Invoice discounts & extra charges (`0006`) | RLS-enabled; positive `amount`, `DISCOUNT | EXTRA_CHARGE`, `reason` |
| 18 | `payment_allocations` | Maps 1 payment across N invoices | Row-locking (`FOR UPDATE`) trigger enforces `allocated_amount <= amount - refunded_amount` and `amount_paid <= amount_due` |
| 19 | `payment_refunds` | Refunds against payment balance | Trigger & service reconcile allocated/unallocated refund amounts safely |
| 20 | `deposits` | Security deposit agreement per allocation | `UNIQUE (allocation_id)`, `CHECK (agreed_amount >= 0)` |
| 21 | `deposit_transactions` | Immutable deposit ledger (`COLLECTION`, `DEDUCTION`, `REFUND`, `ADJUSTMENT`) | `fn_get_deposit_balance(id)` derives balance; `FOR UPDATE` trigger blocks negative balance & blocks `UPDATE`/`DELETE` |
| 22 | `expenses` | Property operating expenses | Categories include `ELECTRICITY`, `WATER`, `MAINTENANCE`, `SALARY`, `FOOD`, `OTHER` (`0006`); soft-void (`is_voided`, `voided_at`, `void_reason`) |

### Operations & Auditing (Tables 23 to 27)
| # | Table | Purpose | Key Constraints |
|---|---|---|---|
| 23 | `complaints` | Tenant complaints linked to property & tenant | Composite FKs `(property_id, owner_id)`, `(tenant_id, owner_id)` |
| 24 | `complaint_updates` | Status transition & comment history | Composite FK `(complaint_id, owner_id)` |
| 25 | `announcements` | Property-wide notices | `CHECK (expires_at IS NULL OR expires_at > published_at)` |
| 26 | `notifications` | Persistent user-targeted alerts | Indexed on `(user_id, is_read, created_at)` + unique partial `(user_id, event_key)` idempotency (`0013`) + `fn_dispatch_notification()` |
| 27 | `audit_logs` | Security & domain audit trail | `owner_id` nullable for platform auth events (`0003`); append-only (`UPDATE`/`DELETE` revoked from `pgconnect_app` + trigger) |

### Public Discovery, Food Menus & Booking Enquiries (Tables 28 to 32)
| # | Table | Purpose | Key Constraints & RLS |
|---|---|---|---|
| 28 | `property_listings` | Marketplace publishing flag, locality, tagline, food availability/charge | `UNIQUE (property_id)`, composite FK to `pg_properties`; `PUBLIC` SELECT only when `is_published` + `ACTIVE` + approved owner |
| 29 | `property_amenities` | Searchable normalized property facilities | `UNIQUE (property_id, code)`, composite FK to `pg_properties`; `PUBLIC` SELECT when publicly listed |
| 30 | `food_menus` | Weekly food menu header per property | `UNIQUE (property_id)`, composite FK to `pg_properties`; `PUBLIC` SELECT only when `is_published` + property publicly listed |
| 31 | `food_menu_items` | Monday to Sunday meal slots (`BREAKFAST`, `LUNCH`, `SNACKS`, `DINNER`) | `UNIQUE (food_menu_id, day_of_week, meal_type)`, `day_of_week` 1 to 7, `diet_type` (`VEG`/`NON_VEG`/`VEG_AND_NON_VEG`) |
| 32 | `booking_inquiries` | Non-allocating visitor/user booking enquiries (`NEW`, `CONTACTED`, `APPROVED`, `REJECTED`, `CONVERTED`, `WITHDRAWN`) | Nullable `user_id` + expiring single-use claim token hash (`0010`), composite FK to `pg_properties`, optional FK to `bookings`, `fn_public_submit_booking_inquiry()`, `fn_claim_booking_inquiry()` |

---

## 5. Migrations (Alembic)

Alembic revisions in `backend/alembic/versions/`:
1. `0001_initial_schema.py`: Phase 2 baseline 25 tables, extensions (`pgcrypto`, `btree_gist`), functions, triggers, and constraints.
2. `0002_rls_policies.py`: Grants for `pgconnect_app` and `ENABLE` + `FORCE` Row-Level Security policies.
3. `0003_phase3_auth_and_audit_updates.py`: `users.status`, nullable `audit_logs.owner_id`, `password_reset_tokens.purpose` & `tenant_id`.
4. `0004_tenant_activation_fn.py`: Helper function/policy updates for tenant activation.
5. `0005_phase4_prop_tenant_book.py`: Property `status` & coordinate checks, tenant PII metadata replacement, booking/allocation status updates & `app_tenant_has_property_access()`.
6. `0006_phase5_financials.py`: `rent_invoices.billing_month`, `owner_receipt_counters`, `rent_adjustments` + RLS, `expenses` soft-void & categories.
7. `0007_public_discovery_and_listings.py` (`0007_discovery_listings`): `property_listings`, `property_amenities`, `app_is_property_publicly_listed()`, `app_public_is_bed_available()`, and scoped `PUBLIC` RLS policies.
8. `0008_food_menus.py`: `food_menus`, `food_menu_items`, and `PG_OWNER`/`TENANT`/`PUBLIC` RLS policies.
9. `0009_booking_inquiries.py`: `booking_inquiries`, `PG_OWNER` isolation RLS, and `fn_public_submit_booking_inquiry()`.
10. `0010_user_linked_inquiries.py`: Nullable `booking_inquiries.user_id`, guest claim token hash/expiry, `WITHDRAWN` status, and `fn_claim_booking_inquiry()`.
11. `0011_tenant_owner_multi_relationship.py`: Replace global `uq_tenants_user_id` with `UNIQUE (owner_id, user_id)` and multi-tenant RLS (`app_user_owns_tenant()`).
12. `0012_email_verification_tokens.py`: Allow `EMAIL_VERIFICATION` tokens in `password_reset_tokens`.
13. `0013_notifications_and_complaints_rls.py`: Add `notifications.event_key` unique index, `fn_dispatch_notification()`, and `p_complaint_updates_tenant_insert` RLS policy.

Run from `backend\` using the `.venv` tools:
- **Apply all migrations**: `..\.venv\Scripts\alembic.exe upgrade head`
- **Check current revision**: `..\.venv\Scripts\alembic.exe current`
- **Rollback one revision / base**: `..\.venv\Scripts\alembic.exe downgrade -1` / `alembic downgrade base`
- **Preview SQL**: `..\.venv\Scripts\alembic.exe upgrade head --sql`

---

## 6. Row-Level Security (RLS) & Connection Pooling

- **Role separation**: `pgconnect_app` is `NOSUPERUSER NOBYPASSRLS`. Every owner/tenant-scoped table has both `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`.
- **Fail-closed context**: Session variables (`app.current_user_id`, `app.current_role`, `app.current_owner_id`, `app.current_tenant_id`) are applied per transaction via `set_config(..., is_local => true)` in [rls.py](../backend/app/database/rls.py).
- **Transaction-local safety**: Because `is_local => true` resets automatically on `COMMIT` or `ROLLBACK`, pooled connections never retain tenant/owner context across requests.
- **Note for SQLAlchemy services**: Never call `db.refresh(obj)` *after* `db.commit()` under `pgconnect_app`, because `set_config(..., is_local => true)` clears on commit (`expire_on_commit=False` preserves already-flushed attributes).

---

## 7. Running Tests (Dedicated PostgreSQL Test DB)

Never use SQLite; tests require `pg_connect_test` and `TEST_DATABASE_URL` / `TEST_MIGRATION_DATABASE_URL` in `backend\.env`.

From `backend\`:
```cmd
..\.venv\Scripts\python.exe -m pytest -v
```
