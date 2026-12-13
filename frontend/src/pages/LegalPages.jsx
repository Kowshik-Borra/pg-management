import { Link } from "react-router-dom";

function LegalShell({ title, effectiveDate, children }) {
  return (
    <div className="min-vh-100 d-flex flex-column bg-white">
      <header className="border-bottom bg-white py-3">
        <div className="container d-flex justify-content-between align-items-center">
          <Link to="/" className="text-decoration-none fw-bold fs-5 text-dark">
            PG Connect
          </Link>
          <div className="d-flex gap-3 align-items-center small">
            <Link to="/privacy" className="text-decoration-none text-secondary">
              Privacy Policy
            </Link>
            <Link to="/terms" className="text-decoration-none text-secondary">
              Terms
            </Link>
            <Link to="/login" className="btn btn-outline-primary btn-sm">
              Sign In
            </Link>
          </div>
        </div>
      </header>

      <main className="container py-5 flex-grow-1" style={{ maxWidth: "820px" }}>
        <h1 className="h2 fw-bold mb-2">{title}</h1>
        <p className="text-muted small mb-4">Effective Date: {effectiveDate}</p>
        <div className="d-flex flex-column gap-4">{children}</div>
      </main>

      <footer className="pgc-footer py-4">
        <div className="container d-flex flex-wrap justify-content-between align-items-center gap-2 small">
          <span>PG Connect Platform</span>
          <div className="d-flex gap-3">
            <Link to="/privacy" className="text-decoration-none text-secondary">
              Privacy Policy
            </Link>
            <Link to="/terms" className="text-decoration-none text-secondary">
              Terms and Conditions
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}

export function PrivacyPolicyPage() {
  return (
    <LegalShell title="Privacy Policy" effectiveDate="December 13, 2026">
      <section>
        <h2 className="h5 fw-semibold mb-2">1. Information We Collect</h2>
        <p className="text-secondary mb-0">
          PG Connect collects account details provided during PG Owner registration, owner-entered
          tenant profile details (name, contact details, and non-sensitive document metadata such as
          document type and last four characters), and visitor booking enquiry contact information
          submitted to request accommodation details.
        </p>
      </section>

      <section>
        <h2 className="h5 fw-semibold mb-2">2. Tenant Isolation and Data Boundaries</h2>
        <p className="text-secondary mb-0">
          Business records for each PG Owner are isolated in PostgreSQL using structural foreign keys
          and database Row-Level Security. Private tenant records, invoices, payment history, and
          expense receipts are restricted to authorized accounts and are not exposed on public
          discovery pages.
        </p>
      </section>

      <section>
        <h2 className="h5 fw-semibold mb-2">3. Authentication and Cookies</h2>
        <p className="text-secondary mb-0">
          Signed-in sessions use short-lived access tokens held in application memory alongside an
          HttpOnly refresh cookie scoped to authentication endpoints. Passwords and refresh tokens are
          cryptographically hashed before storage.
        </p>
      </section>

      <section>
        <h2 className="h5 fw-semibold mb-2">4. Contact</h2>
        <p className="text-secondary mb-0">
          For account correction or data removal requests, tenants should contact their PG property
          operator and PG Owners may reach out to their platform administrator.
        </p>
      </section>
    </LegalShell>
  );
}

export function TermsPage() {
  return (
    <LegalShell title="Terms and Conditions" effectiveDate="December 13, 2026">
      <section>
        <h2 className="h5 fw-semibold mb-2">1. Platform Role</h2>
        <p className="text-secondary mb-0">
          PG Connect provides software tools for PG operators to publish property listings, weekly
          menus, and real-time bed availability, and to manage enquiries, bookings, stays, and rent
          records. Accommodation agreements are entered directly between PG Owners and Tenants.
        </p>
      </section>

      <section>
        <h2 className="h5 fw-semibold mb-2">2. Enquiries Are Not Guaranteed Reservations</h2>
        <p className="text-secondary mb-0">
          Submitting a booking enquiry does not reserve a bed or create an active tenancy. A bed is
          reserved only after an approved PG Owner reviews availability and confirms a booking
          allocation inside the platform.
        </p>
      </section>

      <section>
        <h2 className="h5 fw-semibold mb-2">3. Operator Responsibilities</h2>
        <p className="text-secondary mb-0">
          PG Owners are responsible for ensuring property descriptions, rent figures, rules, food
          menus, and uploaded photographs are accurate and properly licensed. Uploading unlawful or
          fraudulent material may result in account suspension by the platform administrator.
        </p>
      </section>

      <section>
        <h2 className="h5 fw-semibold mb-2">4. Acceptable Use</h2>
        <p className="text-secondary mb-0">
          Automated scraping, enquiry spam, credential sharing, or attempts to bypass owner isolation
          or rate limits are strictly prohibited.
        </p>
      </section>
    </LegalShell>
  );
}
