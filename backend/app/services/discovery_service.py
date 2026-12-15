from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.database.rls import set_public_rls_context
from app.repositories.discovery_repository import DiscoveryRepository
from app.schemas.discovery import (
    AmenityOut,
    ListingUpdate,
    OwnerListingOut,
    PublicImageOut,
    PublicPropertyCardOut,
    PublicPropertyDetailOut,
    PublicSharingOptionOut,
)
from app.services.audit_service import AuditService
from app.services.isolation import require_owner_context


class OwnerListingService:
    """PG Owner service for public marketplace listing configuration, amenities, and publishing."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.ctx = require_owner_context(identity)
        self.db = db
        self.identity = identity
        self.repo = DiscoveryRepository(db)
        self.audit = AuditService(db)

    def _build_owner_listing_out(self, property_id: uuid.UUID) -> OwnerListingOut:
        prop = self.repo.get_property_for_owner_or_404(property_id, self.ctx.owner_id)
        listing = self.repo.get_listing_by_property(self.ctx.owner_id, prop.id)
        amenities = self.repo.list_amenities(self.ctx.owner_id, prop.id)
        return OwnerListingOut(
            property_id=prop.id,
            property_name=prop.name,
            property_status=prop.status,
            is_published=listing.is_published if listing else False,
            published_at=listing.published_at if listing else None,
            tagline=listing.tagline if listing else None,
            locality=listing.locality if listing else None,
            food_availability=listing.food_availability if listing else "NOT_AVAILABLE",
            food_monthly_charge=listing.food_monthly_charge if listing else Decimal("0.00"),
            amenities=[AmenityOut.model_validate(a) for a in amenities],
        )

    def get_listing(self, property_id: uuid.UUID) -> OwnerListingOut:
        return self._build_owner_listing_out(property_id)

    def update_listing(
        self,
        property_id: uuid.UUID,
        payload: ListingUpdate,
        *,
        ip_address: str | None = None,
    ) -> OwnerListingOut:
        prop = self.repo.get_property_for_owner_or_404(property_id, self.ctx.owner_id)
        if prop.status == "ARCHIVED":
            raise ConflictError("Archived properties cannot update public listing details", error_code="PROPERTY_ARCHIVED")

        listing = self.repo.get_or_create_listing(self.ctx.owner_id, prop.id)
        listing.tagline = payload.tagline.strip() if payload.tagline else None
        listing.locality = payload.locality.strip() if payload.locality else None
        listing.food_availability = payload.food_availability
        listing.food_monthly_charge = payload.food_monthly_charge

        if payload.amenities is not None:
            self.repo.replace_amenities(
                self.ctx.owner_id,
                prop.id,
                [item.model_dump() for item in payload.amenities],
            )

        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="LISTING_UPDATED",
            entity_type="property_listings",
            entity_id=listing.id,
            new_values={
                "property_id": str(prop.id),
                "food_availability": listing.food_availability,
                "locality": listing.locality,
            },
            ip_address=ip_address,
        )
        self.db.flush()
        result = self._build_owner_listing_out(prop.id)
        self.db.commit()
        return result

    def set_publish_state(
        self,
        property_id: uuid.UUID,
        *,
        is_published: bool,
        ip_address: str | None = None,
    ) -> OwnerListingOut:
        prop = self.repo.get_property_for_owner_or_404(property_id, self.ctx.owner_id)
        if is_published:
            if prop.status != "ACTIVE":
                raise ConflictError(
                    "Property must be ACTIVE before it can be published publicly",
                    error_code="PROPERTY_NOT_ACTIVE",
                )
            if self.repo.count_bookable_beds(self.ctx.owner_id, prop.id) < 1:
                raise ValidationAppError(
                    "Property must have at least one active non-maintenance bed to publish",
                    error_code="NO_BOOKABLE_BEDS",
                )

        listing = self.repo.get_or_create_listing(self.ctx.owner_id, prop.id)
        listing.is_published = is_published
        if is_published and listing.published_at is None:
            listing.published_at = datetime.now(timezone.utc)

        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="LISTING_PUBLISHED" if is_published else "LISTING_UNPUBLISHED",
            entity_type="property_listings",
            entity_id=listing.id,
            new_values={"property_id": str(prop.id), "is_published": is_published},
            ip_address=ip_address,
        )
        self.db.flush()
        result = self._build_owner_listing_out(prop.id)
        self.db.commit()
        return result


class PublicDiscoveryService:
    """Anonymous PG discovery service executing strictly under PUBLIC PostgreSQL RLS context."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = DiscoveryRepository(db)

    @staticmethod
    def _validate_dates(move_in_date: date | None, end_date: date | None) -> tuple[date, date | None]:
        effective_start = move_in_date or date.today()
        if end_date is not None and end_date <= effective_start:
            raise ValidationAppError("end_date must be after move_in_date", error_code="INVALID_DATE_RANGE")
        return effective_start, end_date

    def _hydrate_cards(
        self,
        pairs: list[tuple],
        *,
        start_date: date,
        end_date: date | None,
    ) -> list[PublicPropertyCardOut]:
        pids = [prop.id for prop, _ in pairs]
        images_map = self.repo.get_public_images(pids)
        amenities_map = self.repo.get_public_amenities(pids)
        avail_map = self.repo.get_public_bed_availability_summary(
            pids, start_date=start_date, end_date=end_date
        )

        cards: list[PublicPropertyCardOut] = []
        for prop, listing in pairs:
            imgs = images_map.get(prop.id, [])
            primary_img = next((i.image_url for i in imgs if i.is_primary), None) or (
                imgs[0].image_url if imgs else None
            )
            sharing = avail_map.get(prop.id, [])
            min_rents = [s["min_monthly_rent"] for s in sharing if s["min_monthly_rent"] is not None]
            max_rents = [s["max_monthly_rent"] for s in sharing if s["max_monthly_rent"] is not None]
            total_beds = sum(s["total_beds"] for s in sharing)
            avail_beds = sum(s["available_beds"] for s in sharing)
            cards.append(
                PublicPropertyCardOut(
                    id=prop.id,
                    slug=prop.slug,
                    name=prop.name,
                    property_type=prop.property_type,
                    city=prop.city,
                    locality=listing.locality,
                    state=prop.state,
                    pincode=prop.pincode,
                    tagline=listing.tagline,
                    primary_image_url=primary_img,
                    min_monthly_rent=min(min_rents) if min_rents else None,
                    max_monthly_rent=max(max_rents) if max_rents else None,
                    latitude=prop.latitude,
                    longitude=prop.longitude,
                    available_beds=avail_beds,
                    total_beds=total_beds,
                    sharing_types=[s["room_type"] for s in sharing],
                    food_availability=listing.food_availability,
                    food_monthly_charge=listing.food_monthly_charge,
                    amenities=[AmenityOut.model_validate(a) for a in amenities_map.get(prop.id, [])[:6]],
                    published_at=listing.published_at,
                )
            )
        return cards

    def search_properties(
        self,
        *,
        offset: int,
        limit: int,
        q: str | None = None,
        city: str | None = None,
        locality: str | None = None,
        pg_type: str | None = None,
        food_availability: str | None = None,
        min_rent: Decimal | None = None,
        max_rent: Decimal | None = None,
        room_type: str | None = None,
        amenities: str | None = None,
        move_in_date: date | None = None,
        end_date: date | None = None,
    ) -> tuple[list[PublicPropertyCardOut], int]:
        start_d, end_d = self._validate_dates(move_in_date, end_date)
        amenity_codes = [c.strip() for c in amenities.split(",")] if amenities else None

        set_public_rls_context(self.db)
        pairs, total = self.repo.list_public_properties(
            offset=offset,
            limit=limit,
            q=q,
            city=city,
            locality=locality,
            pg_type=pg_type,
            food_availability=food_availability,
            min_rent=min_rent,
            max_rent=max_rent,
            room_type=room_type,
            amenity_codes=amenity_codes,
            move_in_date=move_in_date,
            end_date=end_d,
        )
        return self._hydrate_cards(pairs, start_date=start_d, end_date=end_d), total

    def get_featured_properties(self, *, limit: int = 6) -> list[PublicPropertyCardOut]:
        start_d = date.today()
        set_public_rls_context(self.db)
        pairs, _ = self.repo.list_public_properties(offset=0, limit=limit)
        cards = self._hydrate_cards(pairs, start_date=start_d, end_date=None)
        # Prioritize published properties that currently have available beds first, without fabricating data.
        cards.sort(key=lambda c: (c.available_beds > 0, c.available_beds), reverse=True)
        return cards[:limit]

    def get_recent_properties(self, *, limit: int = 6) -> list[PublicPropertyCardOut]:
        start_d = date.today()
        set_public_rls_context(self.db)
        pairs, _ = self.repo.list_public_properties(offset=0, limit=limit)
        return self._hydrate_cards(pairs, start_date=start_d, end_date=None)

    def get_property_detail(
        self,
        slug: str,
        *,
        move_in_date: date | None = None,
        end_date: date | None = None,
    ) -> PublicPropertyDetailOut:
        start_d, end_d = self._validate_dates(move_in_date, end_date)
        set_public_rls_context(self.db)
        found = self.repo.get_public_property_by_slug(slug)
        if found is None:
            raise NotFoundError("Property listing not found", error_code="LISTING_NOT_FOUND")
        prop, listing = found

        images = self.repo.get_public_images([prop.id]).get(prop.id, [])
        amenities = self.repo.get_public_amenities([prop.id]).get(prop.id, [])
        sharing = self.repo.get_public_bed_availability_summary(
            [prop.id], start_date=start_d, end_date=end_d
        ).get(prop.id, [])

        min_rents = [s["min_monthly_rent"] for s in sharing if s["min_monthly_rent"] is not None]
        max_rents = [s["max_monthly_rent"] for s in sharing if s["max_monthly_rent"] is not None]

        return PublicPropertyDetailOut(
            id=prop.id,
            slug=prop.slug,
            name=prop.name,
            property_type=prop.property_type,
            description=prop.description,
            tagline=listing.tagline,
            address_line1=prop.address_line1,
            address_line2=prop.address_line2,
            locality=listing.locality,
            city=prop.city,
            state=prop.state,
            pincode=prop.pincode,
            latitude=prop.latitude,
            longitude=prop.longitude,
            min_monthly_rent=min(min_rents) if min_rents else None,
            max_monthly_rent=max(max_rents) if max_rents else None,
            available_beds=sum(s["available_beds"] for s in sharing),
            total_beds=sum(s["total_beds"] for s in sharing),
            food_availability=listing.food_availability,
            food_monthly_charge=listing.food_monthly_charge,
            house_rules=[str(r) for r in (prop.house_rules or [])],
            images=[PublicImageOut.model_validate(i) for i in images],
            amenities=[AmenityOut.model_validate(a) for a in amenities],
            sharing_options=[PublicSharingOptionOut(**s) for s in sharing],
            query_move_in_date=start_d,
            query_end_date=end_d,
            published_at=listing.published_at,
        )
