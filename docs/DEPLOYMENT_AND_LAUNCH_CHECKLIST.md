# PG Connect: Deployment Preparation and Custom Domain Launch Policy

**Launch Status:** PRE-LAUNCH / STAGING ONLY. Do not treat PG Connect as live or production-ready until a custom domain is connected and verified over HTTPS.

---

## 1. Environment & Secret Configuration

### Backend (`backend/.env`, never commit real secrets)
- Set `APP_ENV=production`.
- Generate a unique `JWT_SECRET_KEY` (minimum 64 random hex characters).
- Configure `DATABASE_URL` using the non-superuser `pgconnect_app` role (`NOSUPERUSER NOBYPASSRLS`) and `MIGRATION_DATABASE_URL` using the schema owner role for migrations only.
- Set `CORS_ORIGINS=["https://your-custom-domain.com"]` (replace HTTP localhost origins before launch).
- Verify rate limits (`LOGIN_RATE_LIMIT_PER_MINUTE`, `PASSWORD_RESET_RATE_LIMIT_PER_MINUTE`, `ENQUIRY_RATE_LIMIT_PER_MINUTE`, `EMAIL_RATE_LIMIT_PER_MINUTE`) and configure shared Redis (`REDIS_URL=redis://redis:6379/0`) for multi-worker deployments.
- Configure production email delivery (`EMAIL_PROVIDER=smtp`, `EMAIL_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS=true`, and `FRONTEND_BASE_URL=https://your-custom-domain.com`).
- Note on HTTPS cookies: When `APP_ENV=production`, `pgc_refresh_token` is issued with `Secure=True`, `HttpOnly=True`, `SameSite=Lax`, so HTTPS termination is mandatory for login/refresh persistence.

### Frontend (`frontend/.env`)
- When served behind [nginx.conf](../frontend/nginx.conf), build with `VITE_API_BASE_URL=/api/v1`.
- If API is hosted on a dedicated subdomain (for example `https://api.your-custom-domain.com/api/v1`), update `VITE_API_BASE_URL` and `CORS_ORIGINS` accordingly.

---

## 2. Database Migration & Backup / Recovery Plan

### Pre-Deploy Migrations
Run from `backend/` using `MIGRATION_DATABASE_URL`:
```cmd
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\alembic.exe current
```
Expected revision: `0013_notif_complaints_rls (head)`.

### Backup Procedure (`pg_dump`)
Take a full custom-format snapshot before every release and on a daily automated schedule:
```cmd
"C:\Program Files\PostgreSQL\19\bin\pg_dump.exe" -U postgres -Fc -d pg_connect -f pg_connect_backup_YYYYMMDD.dump
```
Back up uploaded property photos and `_private` expense receipts (`backend/uploads/`) alongside the database dump.

### Recovery Procedure (`pg_restore`)
Restore into a clean database owned by `postgres` after ensuring the `pgconnect_app` role exists:
```cmd
"C:\Program Files\PostgreSQL\19\bin\createdb.exe" -U postgres pg_connect_restored
"C:\Program Files\PostgreSQL\19\bin\pg_restore.exe" -U postgres -d pg_connect_restored -v pg_connect_backup_YYYYMMDD.dump
```
Verify restored row counts and test `alembic current` before switching traffic.

---

## 3. Container Build Verification (Optional Staging Check)

Container assets (including `redis`, `backend`, and `frontend`) are prepared (not pushed or deployed publicly):
- [docker-compose.yml](../docker-compose.yml)
- [backend/Dockerfile](../backend/Dockerfile)
- [frontend/Dockerfile](../frontend/Dockerfile)
- [frontend/nginx.conf](../frontend/nginx.conf)

---

## 4. Custom Domain & Pre-Launch Gate Checklist

Public launch remains **blocked** until every item below is verified:

- [ ] **Custom domain connected**: Domain owned/approved by project owner and pointed to production host.
- [ ] **DNS configuration verified**: `A` / `AAAA` / `CNAME` records propagated cleanly.
- [ ] **HTTPS enabled**: Valid TLS certificate active; HTTP redirects cleanly to HTTPS; `Secure` refresh cookie tested.
- [ ] **Favicon working**: `/favicon.svg` loads cleanly in browser tab without 404.
- [ ] **Privacy Policy available**: `/privacy` accessible and accurate.
- [ ] **Terms and Conditions available**: `/terms` accessible and accurate.
- [ ] **All critical tests passing**: Backend Pytest suite (`pytest -v`) and Frontend Vitest suite (`npm test`) pass with zero failures.
- [ ] **No broken navigation**: Public, Auth, Legal, Owner, Tenant, and Super Admin routes tested end-to-end.
- [ ] **No major frontend console errors**: Browser developer console verified clean at `360px` mobile, tablet, and desktop widths.
- [ ] **Production database configured**: PostgreSQL database provisioned with `pgconnect_app` (`NOSUPERUSER NOBYPASSRLS`) and `FORCE ROW LEVEL SECURITY`.
- [ ] **Environment variables secured**: Production `.env` / secret store isolated outside Git.
- [ ] **Database migrations verified**: `alembic upgrade head` verified cleanly on production DB (`0013_notif_complaints_rls`).
- [ ] **Email and Redis configured**: Production SMTP provider credentials and shared `REDIS_URL` verified.
- [ ] **Backup and recovery plan reviewed**: Automated `pg_dump` schedule + restore dry run tested.
