# PG Connect Frontend (Phase 6)

React 19 + Vite + Bootstrap 5.3 + React Router 7 + Axios frontend for **PG Connect**.

## Environment Configuration
Copy `.env.example` to `.env`:
```cmd
copy .env.example .env
```
Default variable:
```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

## Scripts
Run from `frontend/`:
- `npm install` — Install dependencies
- `npm run dev` — Start Vite dev server on `http://localhost:5173` (proxies `/api` and `/uploads` to `http://localhost:8000`)
- `npm test` — Run Vitest + React Testing Library suite (`src/__tests__/app.test.jsx`)
- `npm run build` — Build production bundle into `dist/`

## Authentication & Security Architecture
- **In-memory Access Token**: Stored in module memory inside `src/api/client.js`; never written to `localStorage` or `sessionStorage`.
- **Single-Flight `401` Refresh**: On `401`, the Axios response interceptor triggers one `POST /auth/refresh` call (`withCredentials: true`, sending the `HttpOnly` `pgc_refresh_token` cookie), updates the in-memory bearer token, and retries the original request (or clears session on refresh failure).
- **Role-Based Portals (`ProtectedRoute` + `AppLayout`)**:
  - `SUPER_ADMIN` (`/admin/*`): Dashboard, Owners (Approve/Suspend), Platform Properties, Users, Audit Logs.
  - `PG_OWNER` (`/owner/*`): Dashboard, Properties (CRUD, status lifecycle, image upload), Buildings & Rooms (hierarchy tree + availability search), Tenants, Bookings, Active Stays (check-in/check-out), Rent & Payments (bulk/manual invoices, adjustments, partial/full payments, refunds, PDF receipts), Deposits (deductions, refunds, ledger), Expenses (with receipts & void), Reports (revenue, expenses, profitability, Excel export), Profile.
  - `TENANT` (`/tenant/*`): Dashboard, My Accommodation, Active Stay & Deposits, Rent Invoices & PDF Receipts, Profile.
