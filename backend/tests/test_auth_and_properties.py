from decimal import Decimal
import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Bed, Building, Floor, OwnerProfile, PGProperty, Room, User
from tests.conftest import seed_owner_hierarchy


def test_user_email_case_insensitive_uniqueness(db_super_session: Session) -> None:
    u1 = User(email="Owner@PGConnect.com", password_hash="h1", full_name="Owner One", role="PG_OWNER")
    db_super_session.add(u1)
    db_super_session.commit()

    u2 = User(email="owner@pgconnect.com", password_hash="h2", full_name="Owner Two", role="PG_OWNER")
    db_super_session.add(u2)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()


def test_invalid_user_role_rejected(db_super_session: Session) -> None:
    bad_user = User(email="badrole@example.com", password_hash="h", full_name="Bad", role="MANAGER")
    db_super_session.add(bad_user)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()


def test_foreign_key_and_composite_owner_isolation(db_super_session: Session) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="fk_a", slug="fk-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="fk_b", slug="fk-b")

    # Missing owner_id fails FK.
    orphan_prop = PGProperty(
        owner_id=uuid.uuid4(),
        name="Orphan PG",
        slug="orphan-pg",
        address_line1="123 Rd",
        city="Pune",
        state="MH",
        pincode="411001",
    )
    db_super_session.add(orphan_prop)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Composite FK prevents attaching Owner A's building to Owner B's property (or mixing owner_id).
    cross_building = Building(
        owner_id=owner_a["owner_id"],
        property_id=owner_b["property_id"],
        name="Illegal Cross Block",
    )
    db_super_session.add(cross_building)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()


def test_unapproved_owner_cannot_create_property(db_super_session: Session) -> None:
    pending_user = User(
        email="pending_owner@example.com",
        password_hash="h",
        full_name="Pending Owner",
        role="PG_OWNER",
    )
    db_super_session.add(pending_user)
    db_super_session.flush()

    pending_profile = OwnerProfile(
        user_id=pending_user.id,
        business_name="Unapproved PG",
        approval_status="PENDING",
    )
    db_super_session.add(pending_profile)
    db_super_session.flush()

    prop = PGProperty(
        owner_id=pending_profile.id,
        name="Blocked PG",
        slug="blocked-pg",
        address_line1="1 Rd",
        city="BLR",
        state="KA",
        pincode="560001",
    )
    db_super_session.add(prop)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()


def test_room_and_bed_uniqueness_and_capacity_rules(db_super_session: Session) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="uniq", slug="uniq-pg")

    # Duplicate room_number on same floor fails.
    dup_room = Room(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        floor_id=ids["floor_id"],
        room_number="101",
        capacity=2,
        monthly_rent=Decimal("9000.00"),
    )
    db_super_session.add(dup_room)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Same room_number on a different floor succeeds.
    floor2 = Floor(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        building_id=ids["building_id"],
        floor_number=2,
        name="Floor 2",
    )
    db_super_session.add(floor2)
    db_super_session.flush()
    room_f2 = Room(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        floor_id=floor2.id,
        room_number="101",
        capacity=2,
        monthly_rent=Decimal("9500.00"),
    )
    db_super_session.add(room_f2)
    db_super_session.commit()

    # Duplicate bed_number within the same room fails.
    dup_bed = Bed(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        room_id=ids["room_id"],
        bed_number="101-A",
        monthly_rent=Decimal("10000.00"),
    )
    db_super_session.add(dup_bed)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Capacity <= 0 fails.
    zero_cap_room = Room(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        floor_id=ids["floor_id"],
        room_number="102",
        capacity=0,
        monthly_rent=Decimal("8000.00"),
    )
    db_super_session.add(zero_cap_room)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Negative monthly_rent fails.
    neg_rent_room = Room(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        floor_id=ids["floor_id"],
        room_number="103",
        capacity=1,
        monthly_rent=Decimal("-100.00"),
    )
    db_super_session.add(neg_rent_room)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()
