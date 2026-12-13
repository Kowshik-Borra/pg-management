import argparse
from datetime import date

from sqlalchemy import func, select

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.security import hash_password
from app.database.connection import SessionLocal
from app.database.rls import set_rls_context
from app.models.auth import OwnerProfile, User
from app.schemas.rent import BulkInvoiceGenerateRequest
from app.services.rent_service import RentService


def run_generate_invoices(billing_month: date) -> tuple[int, int]:
    """Generate monthly rent invoices across all approved owners."""
    total_generated = 0
    total_skipped = 0
    with SessionLocal() as db:
        with db.begin():
            set_rls_context(db, role="SUPER_ADMIN")
            owners = list(
                db.execute(
                    select(OwnerProfile, User)
                    .join(User, OwnerProfile.user_id == User.id)
                    .where(OwnerProfile.approval_status == "APPROVED", User.status == "ACTIVE")
                ).all()
            )
        for profile, user in owners:
            set_rls_context(db, user_id=user.id, role="PG_OWNER", owner_id=profile.id)
            identity = AuthenticatedIdentity(
                user_id=user.id,
                role="PG_OWNER",
                owner_id=profile.id,
                tenant_id=None,
                user=user,
            )
            res = RentService(db, identity).generate_monthly_invoices(
                BulkInvoiceGenerateRequest(billing_month=billing_month)
            )
            total_generated += res.generated_count
            total_skipped += res.skipped_count
    return total_generated, total_skipped


def run_mark_overdue(as_of: date | None = None) -> int:
    total_updated = 0
    with SessionLocal() as db:
        with db.begin():
            set_rls_context(db, role="SUPER_ADMIN")
            owners = list(
                db.execute(
                    select(OwnerProfile, User)
                    .join(User, OwnerProfile.user_id == User.id)
                    .where(OwnerProfile.approval_status == "APPROVED", User.status == "ACTIVE")
                ).all()
            )
        for profile, user in owners:
            set_rls_context(db, user_id=user.id, role="PG_OWNER", owner_id=profile.id)
            identity = AuthenticatedIdentity(
                user_id=user.id,
                role="PG_OWNER",
                owner_id=profile.id,
                tenant_id=None,
                user=user,
            )
            total_updated += RentService(db, identity).mark_overdue_invoices(as_of_date=as_of)
    return total_updated


def run_create_super_admin(email: str, password: str, full_name: str) -> str:
    """Create (or promote/reset) a SUPER_ADMIN user in the configured database."""
    normalized_email = email.strip().lower()
    with SessionLocal() as db:
        with db.begin():
            set_rls_context(db, role="SUPER_ADMIN")
            existing = db.scalar(select(User).where(func.lower(User.email) == normalized_email))
            if existing is not None:
                existing.password_hash = hash_password(password)
                existing.full_name = full_name.strip()
                existing.role = "SUPER_ADMIN"
                existing.status = "ACTIVE"
                existing.is_active = True
                existing.is_verified = True
                db.flush()
                return f"Updated existing SUPER_ADMIN: {existing.email} (id={existing.id})"
            admin = User(
                email=normalized_email,
                password_hash=hash_password(password),
                full_name=full_name.strip(),
                role="SUPER_ADMIN",
                status="ACTIVE",
                is_active=True,
                is_verified=True,
            )
            db.add(admin)
            db.flush()
            return f"Created SUPER_ADMIN: {admin.email} (id={admin.id})"


def main() -> None:
    parser = argparse.ArgumentParser(description="PG Connect scheduled billing CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate-rent-invoices")
    gen.add_argument("--month", required=True, help="Billing month as YYYY-MM or YYYY-MM-01")

    ov = sub.add_parser("mark-overdue")
    ov.add_argument("--as-of", default=None, help="Cutoff date YYYY-MM-DD")

    sa_cmd = sub.add_parser("create-super-admin")
    sa_cmd.add_argument("--email", required=True, help="Super Admin email")
    sa_cmd.add_argument("--password", required=True, help="Super Admin password (min 8 chars)")
    sa_cmd.add_argument("--full-name", default="Platform Super Admin", help="Display name")

    args = parser.parse_args()
    if args.command == "generate-rent-invoices":
        raw = args.month.strip()
        if len(raw) == 7:
            raw = f"{raw}-01"
        gen_count, skip_count = run_generate_invoices(date.fromisoformat(raw))
        print(f"Generated={gen_count}, Skipped={skip_count}")
    elif args.command == "mark-overdue":
        as_of = date.fromisoformat(args.as_of) if args.as_of else None
        updated = run_mark_overdue(as_of)
        print(f"MarkedOverdue={updated}")
    elif args.command == "create-super-admin":
        if len(args.password) < 8:
            raise SystemExit("Password must be at least 8 characters long.")
        print(run_create_super_admin(args.email, args.password, args.full_name))


if __name__ == "__main__":
    main()
