from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.auth import OwnerProfile, User
from app.models.discovery import BookingInquiry
from app.models.finance import Expense, RentInvoice, RentPayment
from app.models.property import Bed, PGProperty, Room
from app.models.tenant import Booking, Tenant
from app.repositories.tenants_repository import TenantRepository


class DashboardRepository:
    """Role-scoped aggregation queries for owner, tenant, and super-admin dashboards."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_owner_dashboard(self, owner_id: uuid.UUID, *, as_of: date | None = None) -> dict[str, object]:
        today = as_of or date.today()
        month_start = today.replace(day=1)

        total_properties = int(
            self.db.scalar(select(func.count(PGProperty.id)).where(PGProperty.owner_id == owner_id)) or 0
        )
        active_properties = int(
            self.db.scalar(
                select(func.count(PGProperty.id)).where(
                    PGProperty.owner_id == owner_id,
                    PGProperty.status == "ACTIVE",
                )
            )
            or 0
        )
        total_rooms = int(
            self.db.scalar(select(func.count(Room.id)).where(Room.owner_id == owner_id)) or 0
        )

        bed_rows = self.db.execute(
            select(Bed.status, func.count(Bed.id))
            .where(Bed.owner_id == owner_id)
            .group_by(Bed.status)
        ).all()
        bed_counts = {"AVAILABLE": 0, "RESERVED": 0, "OCCUPIED": 0, "MAINTENANCE": 0}
        for st, cnt in bed_rows:
            if st in bed_counts:
                bed_counts[st] = int(cnt)
        total_beds = sum(bed_counts.values())
        occupancy = (
            (Decimal(bed_counts["OCCUPIED"]) * Decimal("100.00") / Decimal(total_beds)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if total_beds > 0
            else Decimal("0.00")
        )

        monthly_income = Decimal(
            str(
                self.db.scalar(
                    select(func.coalesce(func.sum(RentPayment.amount - RentPayment.refunded_amount), Decimal("0.00")))
                    .where(
                        RentPayment.owner_id == owner_id,
                        RentPayment.status.in_(("COMPLETED", "PARTIALLY_REFUNDED")),
                        func.date(RentPayment.paid_at) >= month_start,
                        func.date(RentPayment.paid_at) <= today,
                    )
                )
                or "0.00"
            )
        )
        pending_rent = Decimal(
            str(
                self.db.scalar(
                    select(func.coalesce(func.sum(RentInvoice.balance_due), Decimal("0.00")))
                    .where(
                        RentInvoice.owner_id == owner_id,
                        RentInvoice.status.in_(("PENDING", "PARTIAL", "ISSUED", "PARTIALLY_PAID", "OVERDUE")),
                    )
                )
                or "0.00"
            )
        )
        monthly_expenses = Decimal(
            str(
                self.db.scalar(
                    select(func.coalesce(func.sum(Expense.amount), Decimal("0.00")))
                    .where(
                        Expense.owner_id == owner_id,
                        Expense.is_voided.is_(False),
                        Expense.expense_date >= month_start,
                        Expense.expense_date <= today,
                    )
                )
                or "0.00"
            )
        )

        total_tenants = int(
            self.db.scalar(select(func.count(Tenant.id)).where(Tenant.owner_id == owner_id)) or 0
        )
        active_tenants = int(
            self.db.scalar(
                select(func.count(Tenant.id)).where(Tenant.owner_id == owner_id, Tenant.status == "ACTIVE")
            )
            or 0
        )

        return {
            "total_properties": total_properties,
            "active_properties": active_properties,
            "total_rooms": total_rooms,
            "total_beds": total_beds,
            "available_beds": bed_counts["AVAILABLE"],
            "reserved_beds": bed_counts["RESERVED"],
            "occupied_beds": bed_counts["OCCUPIED"],
            "maintenance_beds": bed_counts["MAINTENANCE"],
            "occupancy_percentage": occupancy,
            "monthly_income": monthly_income,
            "pending_rent": pending_rent,
            "monthly_expenses": monthly_expenses,
            "net_operating_income": monthly_income - monthly_expenses,
            "total_tenants": total_tenants,
            "active_tenants": active_tenants,
        }

    def get_tenant_dashboard(
        self, tenant_id: uuid.UUID | Sequence[uuid.UUID] | None, *, user_id: uuid.UUID | None = None
    ) -> dict[str, object]:
        tids = (
            []
            if tenant_id is None
            else ([tenant_id] if isinstance(tenant_id, uuid.UUID) else list(tenant_id))
        )
        has_open_user_inquiry = False
        if user_id is not None:
            has_open_user_inquiry = (
                self.db.scalar(
                    select(func.count(BookingInquiry.id)).where(
                        BookingInquiry.user_id == user_id,
                        BookingInquiry.status.in_(("NEW", "CONTACTED", "APPROVED")),
                    )
                )
                or 0
            ) > 0

        if not tids:
            return {
                "onboarding_state": "ENQUIRY_PENDING" if has_open_user_inquiry else "NOT_LINKED",
                "has_tenant_profile": False,
                "current_stay": None,
                "next_due_invoice": None,
                "recent_payments": [],
            }

        tenant_repo = TenantRepository(self.db)
        all_stays = tenant_repo.get_stays_for_tenant(tenant_id=tids, active_only=False)
        active_stays = [s for s in all_stays if s[0].status == "ACTIVE"]
        current_stay = active_stays[0] if active_stays else None

        if active_stays:
            onboarding_state = "STAY_ACTIVE"
        elif any(s[0].status in ("CHECKED_OUT", "CLOSED") for s in all_stays):
            onboarding_state = "STAY_COMPLETED"
        elif (
            has_open_user_inquiry
            or any(s[0].status == "RESERVED" for s in all_stays)
            or (
                self.db.scalar(
                    select(func.count(Booking.id)).where(
                        Booking.tenant_id.in_(tids),
                        Booking.status.in_(("PENDING", "APPROVED", "CONFIRMED")),
                    )
                )
                or 0
            )
            > 0
        ):
            onboarding_state = "ENQUIRY_PENDING"
        else:
            onboarding_state = "NOT_LINKED"

        next_due = self.db.scalar(
            select(RentInvoice)
            .where(
                RentInvoice.tenant_id.in_(tids),
                RentInvoice.status.in_(("PENDING", "PARTIAL", "ISSUED", "PARTIALLY_PAID", "OVERDUE")),
                RentInvoice.balance_due > 0,
            )
            .order_by(RentInvoice.due_date.asc())
            .limit(1)
        )
        recent_payments = list(
            self.db.scalars(
                select(RentPayment)
                .where(RentPayment.tenant_id.in_(tids))
                .order_by(RentPayment.paid_at.desc())
                .limit(5)
            ).all()
        )
        return {
            "onboarding_state": onboarding_state,
            "has_tenant_profile": True,
            "current_stay": current_stay,
            "next_due_invoice": next_due,
            "recent_payments": recent_payments,
        }

    def get_admin_dashboard(self) -> dict[str, int]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        return {
            "total_owners": int(self.db.scalar(select(func.count(OwnerProfile.id))) or 0),
            "pending_owners": int(
                self.db.scalar(select(func.count(OwnerProfile.id)).where(OwnerProfile.approval_status == "PENDING")) or 0
            ),
            "approved_owners": int(
                self.db.scalar(select(func.count(OwnerProfile.id)).where(OwnerProfile.approval_status == "APPROVED")) or 0
            ),
            "suspended_owners": int(
                self.db.scalar(select(func.count(OwnerProfile.id)).where(OwnerProfile.approval_status == "SUSPENDED")) or 0
            ),
            "active_properties": int(
                self.db.scalar(select(func.count(PGProperty.id)).where(PGProperty.status == "ACTIVE")) or 0
            ),
            "platform_tenants": int(self.db.scalar(select(func.count(Tenant.id))) or 0),
            "new_registrations_30d": int(
                self.db.scalar(select(func.count(User.id)).where(User.created_at >= cutoff)) or 0
            ),
            "suspended_accounts": int(
                self.db.scalar(select(func.count(User.id)).where(User.status == "SUSPENDED")) or 0
            ),
        }

    def list_all_properties_admin(self, *, offset: int, limit: int) -> tuple[list[tuple[PGProperty, str]], int]:
        stmt = select(PGProperty, OwnerProfile.business_name).join(
            OwnerProfile, PGProperty.owner_id == OwnerProfile.id
        )
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        rows = list(
            self.db.execute(stmt.order_by(PGProperty.created_at.desc()).offset(offset).limit(limit)).all()
        )
        return [(r[0], r[1]) for r in rows], total
