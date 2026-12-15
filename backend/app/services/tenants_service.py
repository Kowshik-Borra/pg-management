from datetime import datetime, timedelta, timezone
from urllib.parse import quote
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ValidationAppError
from app.core.security import generate_opaque_token, hash_password, hash_token
from app.models.auth import User
from app.models.property import Bed, PGProperty, Room
from app.models.tenant import BedAllocation, Tenant
from app.repositories.auth_repository import AuthRepository
from app.repositories.tenants_repository import TenantRepository
from app.schemas.tenants import (
    StaySummaryOut,
    TenantActivationInviteOut,
    TenantCreate,
    TenantOut,
    TenantUpdate,
)
from app.services.audit_service import AuditService
from app.services.email_service import EmailService
from app.services.isolation import get_optional_tenant_context, require_owner_context


class TenantService:
    """Business logic for owner-managed tenant registration, activation linking, and stays."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = TenantRepository(db)
        self.auth_repo = AuthRepository(db)
        self.audit = AuditService(db)
        self.email_service = EmailService()
        self.settings = get_settings()

    def _send_activation_email(
        self,
        *,
        owner_user_id: uuid.UUID,
        to_email: str,
        tenant_name: str,
        raw_token: str,
    ) -> None:
        owner_profile = self.auth_repo.get_owner_profile_by_user_id(owner_user_id)
        business_name = owner_profile.business_name if owner_profile else "PG Connect"
        activation_url = (
            f"{self.settings.frontend_base_url.rstrip('/')}"
            f"/activate-tenant?token={quote(raw_token)}&email={quote(to_email)}"
        )
        self.email_service.send_tenant_activation_email(
            to_email=to_email,
            tenant_name=tenant_name,
            business_name=business_name,
            activation_url=activation_url,
        )

    @staticmethod
    def _to_stay_out(alloc: BedAllocation, prop: PGProperty, room: Room, bed: Bed) -> StaySummaryOut:
        return StaySummaryOut(
            allocation_id=alloc.id,
            property_id=prop.id,
            property_name=prop.name,
            room_id=room.id,
            room_number=room.room_number,
            bed_id=bed.id,
            bed_number=bed.bed_number,
            booking_id=alloc.booking_id,
            start_date=alloc.start_date,
            end_date=alloc.end_date,
            monthly_rent=alloc.monthly_rent,
            status=alloc.status,
            checked_in_at=alloc.checked_in_at,
            checked_out_at=alloc.checked_out_at,
        )

    @staticmethod
    def _to_tenant_out(
        tenant: Tenant,
        *,
        activation_required: bool = False,
        activation_token: str | None = None,
    ) -> TenantOut:
        activation_path = (
            f"/activate-tenant?token={quote(activation_token)}&email={quote(tenant.email)}"
            if activation_token and tenant.email
            else None
        )
        return TenantOut(
            id=tenant.id,
            owner_id=tenant.owner_id,
            user_id=tenant.user_id,
            full_name=tenant.full_name,
            email=tenant.email,
            phone=tenant.phone,
            emergency_contact_name=tenant.emergency_contact_name,
            emergency_contact_phone=tenant.emergency_contact_phone,
            id_proof_type=tenant.id_proof_type,
            id_proof_last4=tenant.id_proof_last4,
            id_proof_doc_ref=tenant.id_proof_doc_ref,
            date_of_birth=tenant.date_of_birth,
            occupation=tenant.occupation,
            permanent_address=tenant.permanent_address,
            status=tenant.status,
            activation_required=activation_required,
            activation_token=activation_token,
            activation_path=activation_path,
            created_at=tenant.created_at,
            updated_at=tenant.updated_at,
        )

    def create_tenant(self, payload: TenantCreate, *, ip_address: str | None = None) -> TenantOut:
        ctx = require_owner_context(self.identity)
        email_norm = str(payload.email).strip().lower() if payload.email else None

        existing_user: User | None = None
        if email_norm:
            existing_by_email = self.repo.get_by_email_ci(ctx.owner_id, email_norm)
            if existing_by_email is not None:
                return self._to_tenant_out(existing_by_email)

            existing_user = self.auth_repo.get_user_by_email(email_norm)
            if existing_user is not None:
                if existing_user.role != "TENANT":
                    raise ConflictError(
                        "Email already belongs to a non-tenant account",
                        error_code="EMAIL_ROLE_CONFLICT",
                    )
                existing_for_owner = self.repo.get_by_user_id_for_owner(ctx.owner_id, existing_user.id)
                if existing_for_owner is not None:
                    return self._to_tenant_out(existing_for_owner)

        if self.repo.get_by_phone(ctx.owner_id, payload.phone) is not None:
            raise ConflictError("A tenant with this phone number already exists", error_code="DUPLICATE_TENANT_PHONE")

        activation_token_raw: str | None = None
        activation_required = False
        linked_user_id: uuid.UUID | None = None

        if email_norm:
            if existing_user is not None:
                linked_user_id = existing_user.id
                activation_required = existing_user.status == "PENDING"
            else:
                pending_user = self.auth_repo.create_user(
                    email=email_norm,
                    password_hash=hash_password(generate_opaque_token()),
                    full_name=payload.full_name,
                    phone=payload.phone.strip(),
                    role="TENANT",
                    status="PENDING",
                    is_active=False,
                    is_verified=False,
                )
                linked_user_id = pending_user.id
                activation_required = True

        tenant = Tenant(
            owner_id=ctx.owner_id,
            user_id=linked_user_id,
            full_name=payload.full_name.strip(),
            email=email_norm,
            phone=payload.phone.strip(),
            emergency_contact_name=payload.emergency_contact_name,
            emergency_contact_phone=payload.emergency_contact_phone,
            id_proof_type=payload.id_proof_type,
            id_proof_last4=payload.id_proof_last4,
            id_proof_doc_ref=payload.id_proof_doc_ref,
            date_of_birth=payload.date_of_birth,
            occupation=payload.occupation,
            permanent_address=payload.permanent_address,
            status="PROSPECT",
        )
        self.db.add(tenant)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "Email or phone is already linked to an existing tenant profile",
                error_code="TENANT_CONFLICT",
            ) from exc

        if activation_required and linked_user_id is not None and email_norm is not None:
            raw_tok = generate_opaque_token()
            self.auth_repo.invalidate_unused_tokens(user_id=linked_user_id, purpose="TENANT_ACTIVATION")
            self.auth_repo.create_password_reset_token(
                user_id=linked_user_id,
                tenant_id=tenant.id,
                purpose="TENANT_ACTIVATION",
                token_hash=hash_token(raw_tok),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=72),
            )
            self._send_activation_email(
                owner_user_id=ctx.user_id,
                to_email=email_norm,
                tenant_name=tenant.full_name,
                raw_token=raw_tok,
            )
            if self.settings.app_env != "production":
                activation_token_raw = raw_tok

        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="TENANT_CREATED",
            entity_type="tenants",
            entity_id=tenant.id,
            new_values={"full_name": tenant.full_name, "linked_user": bool(linked_user_id)},
            ip_address=ip_address,
        )
        self.db.flush()
        self.db.refresh(tenant)
        self.db.commit()
        return self._to_tenant_out(
            tenant,
            activation_required=activation_required,
            activation_token=activation_token_raw,
        )

    def _is_activation_required(self, tenant: Tenant) -> bool:
        if not tenant.email:
            return False
        if tenant.user_id is None:
            return True
        user = self.auth_repo.get_user_by_id(tenant.user_id)
        return user is None or user.status == "PENDING"

    def list_tenants(
        self,
        *,
        offset: int,
        limit: int,
        q: str | None = None,
        status: str | None = None,
    ) -> tuple[list[TenantOut], int]:
        ctx = require_owner_context(self.identity)
        items, total = self.repo.list_tenants(ctx.owner_id, offset=offset, limit=limit, q=q, status=status)
        return [
            self._to_tenant_out(t, activation_required=self._is_activation_required(t))
            for t in items
        ], total

    def get_tenant(self, tenant_id: uuid.UUID) -> TenantOut:
        ctx = require_owner_context(self.identity)
        tenant = self.repo.get_for_owner_or_404(tenant_id, ctx.owner_id, resource_name="Tenant")
        return self._to_tenant_out(
            tenant, activation_required=self._is_activation_required(tenant)
        )

    def issue_activation_invite(
        self, tenant_id: uuid.UUID, *, ip_address: str | None = None
    ) -> TenantActivationInviteOut:
        """Issue or refresh a single-use activation invite link for a pending tenant profile."""
        ctx = require_owner_context(self.identity)
        tenant = self.repo.get_for_owner_or_404(tenant_id, ctx.owner_id, resource_name="Tenant")
        if not tenant.email:
            raise ValidationAppError(
                "Tenant email is required before generating an activation invite",
                error_code="EMAIL_REQUIRED",
            )
        email_norm = tenant.email.strip().lower()
        linked_user: User | None = (
            self.auth_repo.get_user_by_id(tenant.user_id) if tenant.user_id else None
        )
        if linked_user is None:
            existing_user = self.auth_repo.get_user_by_email(email_norm)
            if existing_user is not None:
                if existing_user.role != "TENANT":
                    raise ConflictError(
                        "Email already belongs to a non-tenant account",
                        error_code="EMAIL_ROLE_CONFLICT",
                    )
                linked_user = existing_user
            else:
                linked_user = self.auth_repo.create_user(
                    email=email_norm,
                    password_hash=hash_password(generate_opaque_token()),
                    full_name=tenant.full_name,
                    phone=tenant.phone,
                    role="TENANT",
                    status="PENDING",
                    is_active=False,
                    is_verified=False,
                )
            tenant.user_id = linked_user.id

        if linked_user.status == "ACTIVE" and linked_user.is_active:
            raise ConflictError(
                "Tenant account is already active and can sign in directly with email and password",
                error_code="TENANT_ALREADY_ACTIVATED",
            )
        if linked_user.status == "SUSPENDED":
            raise ConflictError("Tenant user account is suspended", error_code="ACCOUNT_SUSPENDED")

        raw_tok = generate_opaque_token()
        self.auth_repo.invalidate_unused_tokens(user_id=linked_user.id, purpose="TENANT_ACTIVATION")
        self.auth_repo.create_password_reset_token(
            user_id=linked_user.id,
            tenant_id=tenant.id,
            purpose="TENANT_ACTIVATION",
            token_hash=hash_token(raw_tok),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=72),
        )
        self._send_activation_email(
            owner_user_id=ctx.user_id,
            to_email=email_norm,
            tenant_name=tenant.full_name,
            raw_token=raw_tok,
        )
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="TENANT_ACTIVATION_INVITE_ISSUED",
            entity_type="tenants",
            entity_id=tenant.id,
            new_values={"email": email_norm},
            ip_address=ip_address,
        )
        self.db.commit()

        token_out = raw_tok if self.settings.app_env != "production" else None
        path_out = (
            f"/activate-tenant?token={quote(raw_tok)}&email={quote(email_norm)}"
            if token_out
            else None
        )
        return TenantActivationInviteOut(
            tenant_id=tenant.id,
            email=email_norm,
            activation_token=token_out,
            activation_path=path_out,
        )

    def update_tenant(self, tenant_id: uuid.UUID, payload: TenantUpdate) -> TenantOut:
        ctx = require_owner_context(self.identity)
        tenant = self.repo.get_for_owner_or_404(tenant_id, ctx.owner_id, resource_name="Tenant")
        data = payload.model_dump(exclude_unset=True)
        if "email" in data and data["email"] is not None:
            data["email"] = str(data["email"]).strip().lower()
        if "phone" in data and data["phone"] is not None:
            data["phone"] = data["phone"].strip()
        if "full_name" in data and data["full_name"] is not None:
            data["full_name"] = data["full_name"].strip()

        for field, val in data.items():
            setattr(tenant, field, val)

        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Duplicate tenant email or phone", error_code="TENANT_CONFLICT") from exc
        self.db.refresh(tenant)
        self.db.commit()
        return self._to_tenant_out(tenant)

    def get_active_stay(self, tenant_id: uuid.UUID) -> StaySummaryOut | None:
        ctx = require_owner_context(self.identity)
        self.repo.get_for_owner_or_404(tenant_id, ctx.owner_id, resource_name="Tenant")
        rows = self.repo.get_stays_for_tenant(tenant_id=tenant_id, owner_id=ctx.owner_id, active_only=True)
        if not rows:
            return None
        return self._to_stay_out(*rows[0])

    def get_stay_history(self, tenant_id: uuid.UUID) -> list[StaySummaryOut]:
        ctx = require_owner_context(self.identity)
        self.repo.get_for_owner_or_404(tenant_id, ctx.owner_id, resource_name="Tenant")
        rows = self.repo.get_stays_for_tenant(tenant_id=tenant_id, owner_id=ctx.owner_id, active_only=False)
        return [self._to_stay_out(*r) for r in rows]

    def get_my_stays_as_tenant(self) -> list[StaySummaryOut]:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None:
            return []
        rows = self.repo.get_stays_for_tenant(tenant_id=ctx.tenant_ids, active_only=False)
        return [self._to_stay_out(*r) for r in rows]
