from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.database.rls import set_public_rls_context, set_rls_context
from app.models import (
    Bed,
    BedAllocation,
    BookingInquiry,
    FoodMenu,
    FoodMenuItem,
    PGProperty,
    PropertyAmenity,
    PropertyListing,
    Tenant,
)
from tests.conftest import seed_owner_hierarchy


def test_public_rls_hides_unpublished_and_blocks_private_tables(
    db_super_session: Session,
    app_session_factory: sessionmaker[Session],
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="pub_rls_a", slug="pub-rls-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="pub_rls_b", slug="pub-rls-b")

    prop_a = db_super_session.get(PGProperty, owner_a["property_id"])
    prop_b = db_super_session.get(PGProperty, owner_b["property_id"])
    assert prop_a is not None and prop_b is not None
    prop_a.status = "ACTIVE"
    prop_b.status = "ACTIVE"

    # Publish Owner A property; keep Owner B unpublished.
    listing_a = PropertyListing(
        owner_id=owner_a["owner_id"],
        property_id=prop_a.id,
        is_published=True,
        locality="Koramangala",
        food_availability="INCLUDED",
        food_monthly_charge=Decimal("0.00"),
    )
    listing_b = PropertyListing(
        owner_id=owner_b["owner_id"],
        property_id=prop_b.id,
        is_published=False,
        locality="Indiranagar",
    )
    amenity_a = PropertyAmenity(
        owner_id=owner_a["owner_id"],
        property_id=prop_a.id,
        code="WIFI",
        label="High-Speed Wi-Fi",
        category="CONNECTIVITY",
    )
    menu_a = FoodMenu(owner_id=owner_a["owner_id"], property_id=prop_a.id, is_published=True)
    db_super_session.add_all([listing_a, listing_b, amenity_a, menu_a])
    db_super_session.flush()
    db_super_session.add(
        FoodMenuItem(
            owner_id=owner_a["owner_id"],
            property_id=prop_a.id,
            food_menu_id=menu_a.id,
            day_of_week=1,
            meal_type="BREAKFAST",
            item_description="Idli & Sambar",
            diet_type="VEG",
        )
    )
    db_super_session.commit()

    # Under app role with PUBLIC RLS context, only published Owner A listing/property/menu are visible,
    # while tenants/allocations remain completely invisible.
    with app_session_factory() as pub_db:
        with pub_db.begin():
            set_public_rls_context(pub_db)
            visible_props = pub_db.scalars(select(PGProperty)).all()
            assert [p.id for p in visible_props] == [prop_a.id]
            assert len(pub_db.scalars(select(PropertyAmenity)).all()) == 1
            assert len(pub_db.scalars(select(FoodMenuItem)).all()) == 1
            assert pub_db.scalars(select(Tenant)).all() == []
            assert pub_db.scalars(select(BedAllocation)).all() == []

            # Safe availability function works cleanly under PUBLIC role.
            avail_now = pub_db.scalar(
                text("SELECT app_public_is_bed_available(:bid, :sd, :ed)"),
                {"bid": owner_a["bed_id"], "sd": date(2026, 6, 1), "ed": date(2026, 7, 1)},
            )
            assert avail_now is True

            # Visitors can submit a NEW enquiry for published property A via the controlled helper...
            inq_id = pub_db.scalar(
                text(
                    "SELECT fn_public_submit_booking_inquiry("
                    ":pid, :vname, :vphone, :vemail, :mdate, :rtype, :msg, :ip"
                    ")"
                ),
                {
                    "pid": prop_a.id,
                    "vname": "Public Visitor",
                    "vphone": "9876543210",
                    "vemail": None,
                    "mdate": date(2026, 6, 1),
                    "rtype": "DOUBLE",
                    "msg": None,
                    "ip": "127.0.0.1",
                },
            )
            assert inq_id is not None

        # ...but PUBLIC context cannot read any booking_inquiries rows (including its own)!
        with pub_db.begin():
            set_public_rls_context(pub_db)
            assert pub_db.scalars(select(BookingInquiry)).all() == []

            # Submitting to unpublished property B fails cleanly.
            with pytest.raises(Exception):
                pub_db.scalar(
                    text(
                        "SELECT fn_public_submit_booking_inquiry("
                        ":pid, :vname, :vphone, :vemail, :mdate, :rtype, :msg, :ip"
                        ")"
                    ),
                    {
                        "pid": prop_b.id,
                        "vname": "Blocked Visitor",
                        "vphone": "9876543211",
                        "vemail": None,
                        "mdate": date(2026, 6, 1),
                        "rtype": "DOUBLE",
                        "msg": None,
                        "ip": None,
                    },
                )

    # Owner A sees their inquiry; Owner B gets 0 rows; active allocation updates availability check.
    with app_session_factory() as owner_db:
        with owner_db.begin():
            set_rls_context(
                owner_db,
                user_id=owner_b["owner_user_id"],
                role="PG_OWNER",
                owner_id=owner_b["owner_id"],
            )
            assert owner_db.get(BookingInquiry, inq_id) is None

        with owner_db.begin():
            set_rls_context(
                owner_db,
                user_id=owner_a["owner_user_id"],
                role="PG_OWNER",
                owner_id=owner_a["owner_id"],
            )
            fetched = owner_db.get(BookingInquiry, inq_id)
            assert fetched is not None
            assert fetched.visitor_name == "Public Visitor"

    db_super_session.add(
        BedAllocation(
            owner_id=owner_a["owner_id"],
            property_id=prop_a.id,
            tenant_id=owner_a["tenant_id"],
            bed_id=owner_a["bed_id"],
            start_date=date(2026, 6, 1),
            end_date=date(2026, 7, 1),
            monthly_rent=Decimal("10000.00"),
            status="RESERVED",
        )
    )
    db_super_session.commit()

    with app_session_factory() as pub_db:
        with pub_db.begin():
            set_public_rls_context(pub_db)
            avail_after = pub_db.scalar(
                text("SELECT app_public_is_bed_available(:bid, :sd, :ed)"),
                {"bid": owner_a["bed_id"], "sd": date(2026, 6, 10), "ed": date(2026, 6, 20)},
            )
            assert avail_after is False


def test_discovery_unique_constraints_and_composite_fk(db_super_session: Session) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="fk_a", slug="fk-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="fk_b", slug="fk-b")

    # Cross-owner listing insert must fail composite FK.
    bad_listing = PropertyListing(
        owner_id=owner_b["owner_id"],
        property_id=owner_a["property_id"],
        is_published=True,
    )
    db_super_session.add(bad_listing)
    with pytest.raises(IntegrityError):
        db_super_session.flush()
    db_super_session.rollback()

    # Duplicate meal slot per food_menu fails unique constraint.
    menu = FoodMenu(owner_id=owner_a["owner_id"], property_id=owner_a["property_id"], is_published=True)
    db_super_session.add(menu)
    db_super_session.flush()
    db_super_session.add(
        FoodMenuItem(
            owner_id=owner_a["owner_id"],
            property_id=owner_a["property_id"],
            food_menu_id=menu.id,
            day_of_week=2,
            meal_type="LUNCH",
            item_description="Rice & Dal",
        )
    )
    db_super_session.flush()
    db_super_session.add(
        FoodMenuItem(
            owner_id=owner_a["owner_id"],
            property_id=owner_a["property_id"],
            food_menu_id=menu.id,
            day_of_week=2,
            meal_type="LUNCH",
            item_description="Duplicate Slot",
        )
    )
    with pytest.raises(IntegrityError):
        db_super_session.flush()
    db_super_session.rollback()
