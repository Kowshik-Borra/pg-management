from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import BedAllocation, Booking, Tenant
from tests.conftest import seed_owner_hierarchy


def test_only_approved_booking_can_create_allocation(db_super_session: Session) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="book", slug="book-pg")

    pending_booking = Booking(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        preferred_bed_id=ids["bed_id"],
        requested_start_date=date(2026, 1, 1),
        requested_end_date=date(2026, 2, 1),
        agreed_monthly_rent=Decimal("10000.00"),
        status="PENDING",
    )
    db_super_session.add(pending_booking)
    db_super_session.commit()

    alloc = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        bed_id=ids["bed_id"],
        booking_id=pending_booking.id,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 2, 1),
        monthly_rent=Decimal("10000.00"),
        status="RESERVED",
    )
    db_super_session.add(alloc)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()


def test_overlapping_bed_allocations_prevented_and_adjacent_allowed(db_super_session: Session) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="alloc", slug="alloc-pg")

    second_tenant = Tenant(
        owner_id=ids["owner_id"],
        full_name="Second Resident",
        phone="+919900000002",
        status="PROSPECT",
    )
    db_super_session.add(second_tenant)
    db_super_session.flush()

    approved_booking = Booking(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        preferred_bed_id=ids["bed_id"],
        requested_start_date=date(2026, 1, 1),
        requested_end_date=date(2026, 2, 1),
        agreed_monthly_rent=Decimal("10000.00"),
        status="APPROVED",
    )
    db_super_session.add(approved_booking)
    db_super_session.flush()

    # First allocation: [2026-01-01, 2026-02-01) ACTIVE (with owner check-in)
    alloc1 = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        bed_id=ids["bed_id"],
        booking_id=approved_booking.id,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 2, 1),
        monthly_rent=Decimal("10000.00"),
        status="ACTIVE",
        checked_in_at=datetime.now(timezone.utc),
        checked_in_by=ids["owner_user_id"],
    )
    db_super_session.add(alloc1)
    db_super_session.commit()

    # Overlapping RESERVED allocation [2026-01-15, 2026-02-15) must fail via GiST exclusion constraint.
    overlapping = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=second_tenant.id,
        bed_id=ids["bed_id"],
        start_date=date(2026, 1, 15),
        end_date=date(2026, 2, 15),
        monthly_rent=Decimal("10000.00"),
        status="RESERVED",
    )
    db_super_session.add(overlapping)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Adjacent half-open [2026-02-01, 2026-03-01) must succeed!
    adjacent = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=second_tenant.id,
        bed_id=ids["bed_id"],
        start_date=date(2026, 2, 1),
        end_date=date(2026, 3, 1),
        monthly_rent=Decimal("10000.00"),
        status="RESERVED",
    )
    db_super_session.add(adjacent)
    db_super_session.commit()


def test_active_stay_requires_owner_checkin_and_checkout_preserves_history(db_super_session: Session) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="stay", slug="stay-pg")

    # ACTIVE without checked_in_at / checked_in_by fails CHECK constraint.
    bad_active = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        bed_id=ids["bed_id"],
        start_date=date(2026, 1, 1),
        monthly_rent=Decimal("10000.00"),
        status="ACTIVE",
    )
    db_super_session.add(bad_active)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Open-ended ACTIVE allocation succeeds with check-in, then CHECKED_OUT frees overlapping dates.
    stay = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        bed_id=ids["bed_id"],
        start_date=date(2026, 1, 1),
        monthly_rent=Decimal("10000.00"),
        status="ACTIVE",
        checked_in_at=datetime.now(timezone.utc),
        checked_in_by=ids["owner_user_id"],
    )
    db_super_session.add(stay)
    db_super_session.commit()

    stay.status = "CHECKED_OUT"
    stay.end_date = date(2026, 1, 20)
    stay.checked_out_at = datetime.now(timezone.utc)
    stay.checked_out_by = ids["owner_user_id"]
    db_super_session.commit()

    # Historical CHECKED_OUT row remains, and a new allocation starting 2026-01-15 is now permitted.
    new_stay = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        bed_id=ids["bed_id"],
        start_date=date(2026, 1, 15),
        end_date=date(2026, 2, 15),
        monthly_rent=Decimal("10000.00"),
        status="RESERVED",
    )
    db_super_session.add(new_stay)
    db_super_session.commit()
