# PG Connect: UI/UX Design System Specification

**Version:** 1.0
**Applies To:** All public PG discovery pages, auth pages, and authenticated portals (`SUPER_ADMIN`, `PG_OWNER`, `TENANT`).

---

## 1. Visual Direction and Principles

PG Connect must feel like a high-craft hospitality and property management workspace: crisp, editorial, trustworthy, and effortless to scan.

- **Canvas**: Clean white primary backgrounds (`#FFFFFF`) paired with subtle cool-neutral architectural surfaces (`#F8F9FA` and `#F3F4F6`).
- **Hierarchy**: High-contrast dark ink typography, thin crisp 1px structural borders instead of heavy drop shadows, and generous whitespace.
- **Accent**: Refined, grounded **orange accent** reserved purposefully for primary actions, active navigation states, key price/availability highlights, and focus rings.
- **Honesty**: Zero fabricated listings, ratings, counters, placeholder reviews, or decorative visual clutter. Empty states are crisp, structured, and actionable.

### Strictly Prohibited UI Elements
- Gradients (`linear-gradient`, `radial-gradient`) on buttons, cards, heroes, or backgrounds.
- Pill-shaped buttons or oversized rounded capsules (`border-radius: 9999px` on buttons).
- Fake reviews, star ratings, testimonials, customer counters, or fabricated stats.
- Vague marketing filler text or "Made with AI" badges.
- Emojis, decorative icons, or em dashes (`—`) in UI copy, headings, or labels.
- Excessive scroll animations, cursor-following effects, or parallax.
- AI-generated or generic stock property photos.

---

## 2. Design Tokens (CSS Custom Properties)

Define all tokens centrally inside `frontend/src/styles.css` (`:root`):

### 2.1 Color Tokens
| Token | Hex Value | Usage |
|---|---|---|
| `--pgc-bg-page` | `#FFFFFF` | Primary page canvas and main content areas |
| `--pgc-bg-surface` | `#F8F9FA` | Secondary section backgrounds, subtle table headers, filter bars |
| `--pgc-bg-muted` | `#F3F4F6` | Neutral containers, image fallbacks, disabled surfaces |
| `--pgc-ink-primary` | `#111827` | Headings, primary body copy, active values |
| `--pgc-ink-secondary` | `#4B5563` | Supporting descriptions, table labels, metadata |
| `--pgc-ink-muted` | `#6B7280` | Captions, placeholders, timestamps |
| `--pgc-border` | `#E5E7EB` | Card borders, dividers, table cell borders |
| `--pgc-border-strong` | `#D1D5DB` | Input default borders, hover borders |
| `--pgc-accent` | `#EA580C` | Primary CTA buttons, active indicator, link highlight |
| `--pgc-accent-hover` | `#C2410C` | Hover/active state for primary CTA (high white-text contrast) |
| `--pgc-accent-soft` | `#FFF7ED` | Subtle highlight tint (active filter chips, focus tint) |
| `--pgc-accent-border` | `#FDBA74` | Subtle orange outline for selected property cards / notices |
| `--pgc-sidebar-bg` | `#111827` | Portal sidebar surface (preserving crisp high-contrast separation) |
| `--pgc-success` | `#15803D` | `ACTIVE`, `PAID`, `AVAILABLE`, `APPROVED` indicators |
| `--pgc-warning` | `#B45309` | `PENDING`, `RESERVED`, `PARTIAL` indicators |
| `--pgc-danger` | `#B91C1C` | `OVERDUE`, `SUSPENDED`, `MAINTENANCE`, validation errors |

*(Contrast note: `#FFFFFF` text on `#EA580C` achieves ~3.55:1 for large/bold UI text and `#C2410C` achieves 5.18:1; use `#C2410C` for small button text (`14px` regular) or bold `600` weight >= `14px` with `#C2410C` hover so WCAG AA contrast is consistently met.)*

### 2.2 Typography Scale
- **Font Stack**: `'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif` (clean geometric sans, crisp numeric `tabular-nums` for currency `INR` and bed counts).
- **Scale**:
  - Display / Hero Title: `clamp(1.75rem, 3vw, 2.5rem)`, weight `700`, line-height `1.2`, tracking `-0.02em`
  - Page H1: `1.5rem` (`24px`), weight `700`, line-height `1.25`
  - Section H2: `1.25rem` (`20px`), weight `600`, line-height `1.3`
  - Card Title H3: `1.0625rem` (`17px`), weight `600`, line-height `1.35`
  - Body Default: `0.9375rem` (`15px`), weight `400`, line-height `1.55`
  - UI Label / Meta: `0.8125rem` (`13px`), weight `500`, line-height `1.4`

### 2.3 Spacing, Borders, and Shadows
- **Spacing Unit**: `4px` base (`0.25rem`). Standard section padding: `48px` to `64px` desktop, `24px` to `32px` mobile. Card internal padding: `20px` (`1.25rem`). Grid gutter: `16px` (`1rem`) or `24px` (`1.5rem`).
- **Border Radius**: Crisp architectural corners (`--pgc-radius-sm: 4px`, `--pgc-radius-md: 6px`, `--pgc-radius-lg: 8px`). Buttons always use `6px` radius, **never** pill shapes.
- **Shadows**: Flat by default with `1px solid var(--pgc-border)`; subtle elevation only on interactive cards hover and modals:
  - `--pgc-shadow-sm: 0 1px 2px rgba(17, 24, 39, 0.04);`
  - `--pgc-shadow-hover: 0 6px 16px rgba(17, 24, 39, 0.06);`
  - `--pgc-shadow-modal: 0 12px 32px rgba(17, 24, 39, 0.12);`

---

## 3. Core Component Specifications

1. **Buttons**:
   - `Primary`: `#C2410C` / `#EA580C` solid background, `#FFFFFF` text, `6px` radius, `font-weight: 600`.
   - `Secondary`: `#FFFFFF` background, `1px solid #D1D5DB` border, `#111827` text.
   - `Danger`: `#B91C1C` outline or solid for destructive confirmation modals.
   - `Disabled`: `opacity: 0.6`, explicit `pointer-events: none` and loading text (`"Saving..."`) during API submission.
2. **Inputs and Forms**:
   - `1px solid #D1D5DB`, `6px` radius, `min-height: 40px`, visible `2px solid #EA580C` outline (`outline-offset: 1px`) on `:focus-visible`.
   - Always paired with `<label htmlFor>` and inline `.invalid-feedback` rendered from client and Pydantic/FastAPI errors.
3. **Cards (`pgc-card`)**:
   - `#FFFFFF` background, `1px solid #E5E7EB`, `8px` radius, no gradients. Interactive property cards transition `border-color` and `box-shadow` subtly (`150ms ease`).
4. **Status Indicators (Badges / Tags)**:
   - Rectangular tags with `4px` radius (`border-radius: 4px`, **never pill**), subtle tinted background + high-contrast text (`AVAILABLE`, `RESERVED`, `OCCUPIED`, `MAINTENANCE`, `PUBLISHED`, `DRAFT`).
5. **Navigation**:
   - **Public Header**: White background, `1px solid #E5E7EB` bottom border, PG Connect wordmark + SVG mark, Explore PGs, Owner Portal / Sign In, Register PG links; collapses cleanly into a mobile menu below `lg` (`992px`).
   - **Authenticated Shell (`AppLayout`)**: Preserves role sidebar on `>= 992px` and accessible mobile offcanvas drawer on `< 992px`, styled with `--pgc-accent` active highlight.
6. **Tables, Modals, Alerts, and States**:
   - Tables (`DataTable`) wrapped in `.table-responsive`, `#F8F9FA` header row, `tabular-nums` alignment for INR amounts.
   - Modals (`ConfirmModal`) trap keyboard escape cleanly and confirm irreversible actions.
   - Loading states use clean skeleton placeholders (`pgc-skeleton` neutral pulse without flashy shimmer) or `LoadingSpinner`.
   - Empty states (`EmptyState`) explain clearly why a section is empty and provide a sensible next action (e.g., reset filters or publish first property).

---

## 4. Responsive Breakpoints and Motion Policy

- **Breakpoints**: Mobile (`360px` to `575px`), Small (`576px+`), Tablet (`768px+`), Desktop Sidebar (`992px+`), Wide Container (`1200px+`).
- **Motion Rules**:
  - Allowed transitions (`150ms` to `200ms` `cubic-bezier(0.2, 0, 0, 1)`): hover card elevation/border, image gallery slide/fade, dropdown expand, filter drawer toggle, Chart.js initial controlled draw (`animation.duration <= 350`).
  - Disrespecting `prefers-reduced-motion` is forbidden:
    ```css
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
      }
    }
    ```

---

## 5. Legal, Favicon, and Map/Chart Standards

- **Favicon and Metadata**: Custom minimal geometric SVG/ICO PG Connect favicon placed in `frontend/public/`, referenced cleanly in `index.html` alongside accurate title and meta description.
- **Leaflet Maps**: Clean tile layer with a single marker at the property's verified `latitude`/`longitude` (rendered only when coordinates are present; never invent fake coordinates).
- **Chart.js**: Crisp white chart cards on the owner dashboard/reports using neutral `#E5E7EB` gridlines, `#111827` labels, and `#EA580C` / `#4B5563` bar/line series with controlled short transitions.
