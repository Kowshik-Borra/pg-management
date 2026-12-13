# PG Connect Frontend

React 19 + Vite + Bootstrap 5.3 + React Router 7 + Axios + Leaflet + Chart.js frontend for **PG Connect**.

## Environment Configuration
Copy `.env.example` to `.env`:
```cmd
copy .env.example .env
```
Default local variable:
```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
```
*(In Docker/Nginx staging/production builds, `VITE_API_BASE_URL=/api/v1` proxies cleanly via [nginx.conf](file:///c:/Users/kowshik/OneDrive/Desktop/mainpg/frontend/nginx.conf).)*

## Scripts
Run from `frontend/`:
- `npm install` : Install dependencies
- `npm run dev` : Start Vite dev server on `http://localhost:5173` (proxies `/api` and `/uploads` to `http://localhost:8000`)
- `npm test` : Run Vitest + React Testing Library suite (`src/__tests__/app.test.jsx`)
- `npm run build` : Build route-split production bundle into `dist/`

## Authentication, Design System & Portals
- **In-memory Access Token**: Stored in module memory inside `src/api/client.js`; never written to `localStorage` or `sessionStorage`.
- **Single-Flight `401` Refresh**: On `401`, the Axios response interceptor triggers one `POST /auth/refresh` call (`withCredentials: true`, sending the `HttpOnly` `pgc_refresh_token` cookie), updates the in-memory bearer token, and retries the original request.
- **Design System (`src/styles.css`)**: Clean white/neutral surfaces (`#FFFFFF` / `#F8F9FA`), grounded orange accent (`#EA580C` / `#C2410C`), rectangular tags and controls (no gradients or pill capsules), and `prefers-reduced-motion` compliance.
- **Public & Legal Routes**: `/` (Homepage), `/pgs` (Explore & Filter), `/pgs/:slug` (Property Details + Leaflet Map + Enquiry Form), `/pgs/:slug/food-menu`, `/pgs/:slug/enquire`, `/privacy`, `/terms`.
- **Authenticated Portals (`ProtectedRoute` + `AppLayout`)**:
  - `SUPER_ADMIN` (`/admin/*`): Dashboard, Owners, Platform Properties, Users, Audit Logs.
  - `PG_OWNER` (`/owner/*`): Dashboard, Properties (with Leaflet picker), Public Listing (`/owner/listings`), Food Menu (`/owner/food-menu`), Enquiries (`/owner/inquiries`), Buildings & Rooms, Tenants, Bookings, Active Stays, Rent & Payments, Deposits, Expenses (private receipt download), Reports (Chart.js + `.xlsx` export), Profile.
  - `TENANT` (`/tenant/*`): Dashboard, My Accommodation, Active Stay & Deposits, Rent Invoices & PDF Receipts, Profile.
