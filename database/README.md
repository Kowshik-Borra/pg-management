# PG Connect SQL Schema & Seeds

## Authoritative Migration Path vs. Baseline SQL
- **Recommended**: Use **Alembic** in `backend/alembic/` (`alembic upgrade head`), which applies migrations `0001` through `0013` (`0013_notif_complaints_rls` head: baseline schema, Phase 3 auth updates, Phase 4 property/tenant/booking updates, Phase 5 financial ledger tables, discovery listings & food menus, user-linked enquiries, multi-owner tenant profiles, email verification tokens, notifications idempotency, and complaint update RLS).
- **Raw SQL Baseline (`database/schema/`)**: Represents the initial Phase 2 schema snapshot (`001` to `007`). Subsequent changes live in `backend/alembic/versions/0003` through `0013`.

## Raw SQL Execution Order (`database/schema/`)
1. `001_extensions_and_functions.sql` - Installs `pgcrypto`, `btree_gist`, and shared trigger/RLS helper functions.
2. `002_auth_tables.sql` - `users`, `owner_profiles`, `refresh_tokens`, `password_reset_tokens`.
3. `003_property_tables.sql` - `pg_properties`, `property_images`, `buildings`, `floors`, `rooms`, `beds`.
4. `004_tenant_and_booking_tables.sql` - `tenants`, `bookings`, `bed_allocations` (including the GiST exclusion constraint).
5. `005_financial_tables.sql` - `rent_invoices`, `rent_payments`, `payment_allocations`, `payment_refunds`, `deposits`, `deposit_transactions`, `expenses`.
6. `006_operations_and_audit_tables.sql` - `complaints`, `complaint_updates`, `announcements`, `notifications`, `audit_logs`.
7. `007_rls_policies.sql` - Grants for `pgconnect_app` and Row-Level Security (`ENABLE` + `FORCE`) policies.

## Development Seed & Creating a Login-Ready Super Admin
- `database/seeds/001_dev_seed.sql` uses placeholder password hash strings that cannot log in directly through Argon2id verification.
- To create an active, login-ready `SUPER_ADMIN` user after running `alembic upgrade head`, use the CLI from `backend\`:
  ```cmd
  ..\.venv\Scripts\python.exe -m app.cli create-super-admin --email admin@pgconnect.com --password YourStrongPassword
  ```
