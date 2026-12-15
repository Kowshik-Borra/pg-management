from datetime import datetime, timedelta, timezone
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, UnauthorizedError, ValidationAppError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.database.rls import set_rls_context
from app.models.auth import User
from app.repositories.auth_repository import AuthRepository
from app.schemas.auth import (
    LoginRequest,
    OwnerRegisterOut,
    OwnerRegisterRequest,
    ResetPasswordRequest,
    TenantActivateRequest,
    TenantRegisterRequest,
    TokenPairOut,
    UserOut,
)
from app.services.email_service import EmailService
from app.services.notifications_service import NotificationService

# Precomputed dummy Argon2id hash to equalize invalid-email login timing.
_DUMMY_PASSWORD_HASH = hash_password("pg-connect-dummy-password-never-used")


class AuthService:
    """Business logic for registration, login, token rotation, password resets, and tenant activation."""

    def __init__(self, db: Session, email_service: EmailService | None = None) -> None:
        self.db = db
        self.repo = AuthRepository(db)
        self.settings = get_settings()
        self.email = email_service or EmailService()

    def _resolve_role_context(self, user: User) -> tuple[uuid.UUID | None, uuid.UUID | None]:
        """Resolve owner_id or tenant_id from the database under transaction-local RLS."""
        if user.role == "PG_OWNER":
            set_rls_context(self.db, user_id=user.id, role="PG_OWNER")
            profile = self.repo.get_owner_profile_by_user_id(user.id)
            return (profile.id if profile else None), None
        if user.role == "TENANT":
            set_rls_context(self.db, user_id=user.id, role="TENANT")
            tenant = self.repo.get_tenant_by_user_id(user.id)
            return None, (tenant.id if tenant else None)
        return None, None

    def _issue_token_pair(
        self,
        *,
        user: User,
        owner_id: uuid.UUID | None,
        tenant_id: uuid.UUID | None,
        ip_address: str | None,
        user_agent: str | None,
    ) -> TokenPairOut:
        access_token, expires_in = create_access_token(
            user_id=user.id,
            role=user.role,
            owner_id=owner_id,
            tenant_id=tenant_id,
        )
        raw_refresh = generate_opaque_token()
        refresh_hash = hash_token(raw_refresh)
        expires_at = datetime.now(timezone.utc) + timedelta(days=self.settings.refresh_token_expire_days)
        self.repo.create_refresh_token(
            user_id=user.id,
            token_hash=refresh_hash,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        return TokenPairOut(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=expires_in,
            user=UserOut(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                phone=user.phone,
                role=user.role,
                status=user.status,
                is_verified=user.is_verified,
                owner_id=owner_id,
                tenant_id=tenant_id,
            ),
        )

    def _create_and_send_verification(self, user: User) -> str:
        self.repo.invalidate_unused_tokens(user_id=user.id, purpose="EMAIL_VERIFICATION")
        raw_tok = generate_opaque_token()
        expires_at = datetime.now(timezone.utc) + timedelta(
            hours=self.settings.email_verification_expire_hours
        )
        self.repo.create_password_reset_token(
            user_id=user.id,
            tenant_id=None,
            purpose="EMAIL_VERIFICATION",
            token_hash=hash_token(raw_tok),
            expires_at=expires_at,
        )
        verify_url = f"{self.settings.frontend_base_url.rstrip('/')}/verify-email?token={raw_tok}"
        self.email.send_verification_email(
            to_email=user.email,
            full_name=user.full_name,
            verify_url=verify_url,
        )
        return raw_tok

    def register_owner(self, payload: OwnerRegisterRequest, *, ip_address: str | None = None) -> OwnerRegisterOut:
        existing = self.repo.get_user_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email already exists", error_code="EMAIL_ALREADY_EXISTS")

        approval_required = self.settings.owner_approval_required
        user_status = "PENDING" if approval_required else "ACTIVE"
        approval_status = "PENDING" if approval_required else "APPROVED"
        now = datetime.now(timezone.utc)

        user = self.repo.create_user(
            email=payload.email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
            phone=payload.phone,
            role="PG_OWNER",
            status=user_status,
            is_active=not approval_required,
            is_verified=False,
        )
        # Set transaction-local RLS context so owner_profiles WITH CHECK passes for this new owner.
        set_rls_context(self.db, user_id=user.id, role="PG_OWNER")
        profile = self.repo.create_owner_profile(
            user_id=user.id,
            business_name=payload.business_name,
            city=payload.city,
            state=payload.state,
            pincode=payload.pincode,
            approval_status=approval_status,
            approved_at=None if approval_required else now,
        )
        self.repo.write_auth_audit_log(
            owner_id=profile.id,
            actor_user_id=user.id,
            actor_role="PG_OWNER",
            action="OWNER_REGISTERED",
            entity_type="owner_profiles",
            entity_id=profile.id,
            new_values={"status": user_status, "approval_status": approval_status},
            ip_address=ip_address,
        )
        self._create_and_send_verification(user)
        self.db.commit()

        return OwnerRegisterOut(
            user=UserOut(
                id=user.id,
                email=user.email,
                full_name=user.full_name,
                phone=user.phone,
                role=user.role,
                status=user.status,
                is_verified=user.is_verified,
                owner_id=profile.id,
                tenant_id=None,
            ),
            owner_id=profile.id,
            approval_status=profile.approval_status,
        )

    def register_tenant(
        self,
        payload: TenantRegisterRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairOut:
        """Register an active tenant user account with email and password (unverified until confirmed)."""
        existing = self.repo.get_user_by_email(payload.email)
        if existing is not None:
            if existing.role == "TENANT" and existing.status == "PENDING":
                raise ConflictError(
                    "Your email was pre-registered by a PG owner. Open the activation link from your owner to set your password.",
                    error_code="TENANT_INVITE_PENDING",
                )
            raise ConflictError("An account with this email already exists", error_code="EMAIL_ALREADY_EXISTS")

        user = self.repo.create_user(
            email=payload.email,
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
            phone=payload.phone.strip() if payload.phone else None,
            role="TENANT",
            status="ACTIVE",
            is_active=True,
            is_verified=False,
        )
        pair = self._issue_token_pair(
            user=user,
            owner_id=None,
            tenant_id=None,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.repo.write_auth_audit_log(
            owner_id=None,
            actor_user_id=user.id,
            actor_role="TENANT",
            action="TENANT_REGISTERED",
            entity_type="users",
            entity_id=user.id,
            new_values={"status": "ACTIVE", "is_verified": False},
            ip_address=ip_address,
        )
        self._create_and_send_verification(user)
        self.db.commit()
        return pair

    def login(
        self,
        payload: LoginRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairOut:
        user = self.repo.get_user_by_email(payload.email)
        if user is None:
            verify_password(payload.password, _DUMMY_PASSWORD_HASH)
            self.repo.write_auth_audit_log(
                owner_id=None,
                actor_user_id=None,
                actor_role=None,
                action="LOGIN_FAILED",
                entity_type="users",
                entity_id=None,
                new_values={"reason": "invalid_credentials"},
                ip_address=ip_address,
            )
            self.db.commit()
            raise UnauthorizedError("Invalid email or password", error_code="INVALID_CREDENTIALS")

        if not verify_password(payload.password, user.password_hash):
            self.repo.write_auth_audit_log(
                owner_id=None,
                actor_user_id=user.id,
                actor_role=user.role,
                action="LOGIN_FAILED",
                entity_type="users",
                entity_id=user.id,
                new_values={"reason": "invalid_credentials"},
                ip_address=ip_address,
            )
            self.db.commit()
            raise UnauthorizedError("Invalid email or password", error_code="INVALID_CREDENTIALS")

        if user.status == "PENDING":
            self.repo.write_auth_audit_log(
                owner_id=None,
                actor_user_id=user.id,
                actor_role=user.role,
                action="LOGIN_BLOCKED",
                entity_type="users",
                entity_id=user.id,
                new_values={"reason": "account_pending"},
                ip_address=ip_address,
            )
            self.db.commit()
            pending_msg = (
                "Tenant account awaits activation. Open the activation link from your PG owner to set your password."
                if user.role == "TENANT"
                else "Account is pending approval"
            )
            raise ForbiddenError(pending_msg, error_code="ACCOUNT_PENDING")

        if user.status == "SUSPENDED" or not user.is_active:
            self.repo.write_auth_audit_log(
                owner_id=None,
                actor_user_id=user.id,
                actor_role=user.role,
                action="LOGIN_BLOCKED",
                entity_type="users",
                entity_id=user.id,
                new_values={"reason": "account_suspended"},
                ip_address=ip_address,
            )
            self.db.commit()
            raise ForbiddenError("Account is suspended", error_code="ACCOUNT_SUSPENDED")

        owner_id, tenant_id = self._resolve_role_context(user)
        if user.role == "PG_OWNER":
            profile = self.repo.get_owner_profile_by_user_id(user.id)
            if profile is None or profile.approval_status != "APPROVED":
                raise ForbiddenError("Owner account is not approved", error_code="OWNER_NOT_APPROVED")

        user.last_login_at = datetime.now(timezone.utc)
        token_pair = self._issue_token_pair(
            user=user,
            owner_id=owner_id,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.repo.write_auth_audit_log(
            owner_id=owner_id,
            actor_user_id=user.id,
            actor_role=user.role,
            action="LOGIN_SUCCESS",
            entity_type="users",
            entity_id=user.id,
            ip_address=ip_address,
        )
        self.db.commit()
        return token_pair

    def refresh_tokens(
        self,
        raw_refresh_token: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairOut:
        token_hash = hash_token(raw_refresh_token)
        stored = self.repo.get_refresh_token_by_hash(token_hash, for_update=True)
        if stored is None:
            raise UnauthorizedError("Invalid refresh token", error_code="INVALID_REFRESH_TOKEN")

        now = datetime.now(timezone.utc)
        if stored.revoked_at is not None:
            # Reuse of a rotated/revoked refresh token revokes the user's active token family.
            self.repo.revoke_all_user_refresh_tokens(stored.user_id)
            self.db.commit()
            raise UnauthorizedError("Refresh token has been revoked", error_code="REFRESH_TOKEN_REVOKED")

        if stored.expires_at <= now:
            raise UnauthorizedError("Refresh token has expired", error_code="REFRESH_TOKEN_EXPIRED")

        user = self.repo.get_user_by_id(stored.user_id)
        if user is None:
            raise UnauthorizedError("User not found", error_code="INVALID_REFRESH_TOKEN")
        if user.status != "ACTIVE" or not user.is_active:
            raise ForbiddenError("Account is not active", error_code="ACCOUNT_INACTIVE")

        owner_id, tenant_id = self._resolve_role_context(user)
        new_pair = self._issue_token_pair(
            user=user,
            owner_id=owner_id,
            tenant_id=tenant_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        new_row = self.repo.get_refresh_token_by_hash(hash_token(new_pair.refresh_token))
        stored.revoked_at = now
        stored.replaced_by_token_id = new_row.id if new_row else None
        self.db.commit()
        return new_pair

    def logout(self, raw_refresh_token: str, *, ip_address: str | None = None) -> None:
        stored = self.repo.get_refresh_token_by_hash(hash_token(raw_refresh_token))
        if stored is None:
            raise UnauthorizedError("Invalid refresh token", error_code="INVALID_REFRESH_TOKEN")

        if stored.revoked_at is None:
            stored.revoked_at = datetime.now(timezone.utc)
            user = self.repo.get_user_by_id(stored.user_id)
            self.repo.write_auth_audit_log(
                owner_id=None,
                actor_user_id=stored.user_id,
                actor_role=user.role if user else None,
                action="LOGOUT",
                entity_type="users",
                entity_id=stored.user_id,
                ip_address=ip_address,
            )
            self.db.commit()

    def verify_email(self, raw_token: str, *, ip_address: str | None = None) -> UserOut:
        """Verify a user's email address using a single-use expiring token."""
        token_row = self.repo.get_password_reset_token_by_hash(
            hash_token(raw_token),
            purpose="EMAIL_VERIFICATION",
        )
        now = datetime.now(timezone.utc)
        if token_row is None or token_row.used_at is not None or token_row.expires_at <= now or token_row.user_id is None:
            raise UnauthorizedError("Invalid or expired email verification token", error_code="INVALID_VERIFICATION_TOKEN")

        user = self.repo.get_user_by_id(token_row.user_id)
        if user is None or user.status == "SUSPENDED":
            raise ForbiddenError("Account is not eligible for verification", error_code="ACCOUNT_SUSPENDED")

        user.is_verified = True
        token_row.used_at = now
        owner_id, tenant_id = self._resolve_role_context(user)
        self.repo.write_auth_audit_log(
            owner_id=owner_id,
            actor_user_id=user.id,
            actor_role=user.role,
            action="EMAIL_VERIFIED",
            entity_type="users",
            entity_id=user.id,
            ip_address=ip_address,
        )
        NotificationService(self.db).notify_user(
            user_id=user.id,
            owner_id=owner_id,
            notification_type="EMAIL_VERIFIED",
            title="Email verified",
            message="Your email address has been verified successfully.",
            payload={"user_id": str(user.id)},
            event_key=f"user:{user.id}:email_verified",
        )
        self.db.commit()
        return UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            role=user.role,
            status=user.status,
            is_verified=user.is_verified,
            owner_id=owner_id,
            tenant_id=tenant_id,
        )

    def resend_verification(self, email: str, *, ip_address: str | None = None) -> None:
        """Re-issue an email verification link if account exists and is unverified."""
        user = self.repo.get_user_by_email(email)
        if user is None or user.status == "SUSPENDED" or user.is_verified:
            return
        self._create_and_send_verification(user)
        self.repo.write_auth_audit_log(
            owner_id=None,
            actor_user_id=user.id,
            actor_role=user.role,
            action="EMAIL_VERIFICATION_RESENT",
            entity_type="users",
            entity_id=user.id,
            ip_address=ip_address,
        )
        self.db.commit()

    def initiate_password_reset(self, email: str, *, ip_address: str | None = None) -> str | None:
        """Create a single-use password reset token and email reset link without leaking user existence."""
        user = self.repo.get_user_by_email(email)
        if user is None or user.status == "SUSPENDED" or not user.is_active:
            return None

        self.repo.invalidate_unused_tokens(user_id=user.id, purpose="PASSWORD_RESET")
        raw_token = generate_opaque_token()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=self.settings.reset_token_expire_minutes)
        self.repo.create_password_reset_token(
            user_id=user.id,
            tenant_id=None,
            purpose="PASSWORD_RESET",
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
        )
        reset_url = f"{self.settings.frontend_base_url.rstrip('/')}/reset-password?token={raw_token}"
        self.email.send_password_reset_email(
            to_email=user.email,
            full_name=user.full_name,
            reset_url=reset_url,
            expires_minutes=self.settings.reset_token_expire_minutes,
        )
        self.repo.write_auth_audit_log(
            owner_id=None,
            actor_user_id=user.id,
            actor_role=user.role,
            action="PASSWORD_RESET_REQUESTED",
            entity_type="users",
            entity_id=user.id,
            ip_address=ip_address,
        )
        self.db.commit()
        return raw_token

    def reset_password(self, payload: ResetPasswordRequest, *, ip_address: str | None = None) -> None:
        token_row = self.repo.get_password_reset_token_by_hash(
            hash_token(payload.token),
            purpose="PASSWORD_RESET",
        )
        now = datetime.now(timezone.utc)
        if token_row is None or token_row.used_at is not None or token_row.expires_at <= now or token_row.user_id is None:
            raise UnauthorizedError("Invalid or expired password reset token", error_code="INVALID_RESET_TOKEN")

        user = self.repo.get_user_by_id(token_row.user_id)
        if user is None or user.status == "SUSPENDED" or not user.is_active:
            raise ForbiddenError("Account is not eligible for password reset", error_code="ACCOUNT_INACTIVE")

        user.password_hash = hash_password(payload.new_password)
        token_row.used_at = now
        self.repo.revoke_all_user_refresh_tokens(user.id)
        self.repo.write_auth_audit_log(
            owner_id=None,
            actor_user_id=user.id,
            actor_role=user.role,
            action="PASSWORD_RESET_COMPLETED",
            entity_type="users",
            entity_id=user.id,
            ip_address=ip_address,
        )
        self.db.commit()

    def create_tenant_activation_token(self, tenant_id: uuid.UUID, *, expires_hours: int = 24) -> str:
        """Issue a single-use activation token for an owner-registered tenant profile."""
        raw_token = generate_opaque_token()
        expires_at = datetime.now(timezone.utc) + timedelta(hours=expires_hours)
        self.repo.create_password_reset_token(
            user_id=None,
            tenant_id=tenant_id,
            purpose="TENANT_ACTIVATION",
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
        )
        self.db.commit()
        return raw_token

    def activate_tenant(
        self,
        payload: TenantActivateRequest,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairOut:
        token_row = self.repo.get_password_reset_token_by_hash(
            hash_token(payload.token),
            purpose="TENANT_ACTIVATION",
        )
        now = datetime.now(timezone.utc)
        if token_row is None or token_row.used_at is not None or token_row.expires_at <= now or token_row.tenant_id is None:
            raise UnauthorizedError("Invalid or expired activation token", error_code="INVALID_ACTIVATION_TOKEN")

        set_rls_context(self.db, role="TENANT", tenant_id=token_row.tenant_id)
        tenant = self.repo.get_tenant_by_id(token_row.tenant_id)
        if tenant is None:
            raise NotFoundError("Tenant profile not found", error_code="TENANT_NOT_FOUND")

        if tenant.user_id is not None:
            existing_user = self.repo.get_user_by_id(tenant.user_id)
            if existing_user is None:
                raise NotFoundError("Linked user account not found", error_code="USER_NOT_FOUND")
            if existing_user.status == "ACTIVE" and existing_user.is_active:
                raise ConflictError("Tenant account is already activated", error_code="TENANT_ALREADY_ACTIVATED")
            if existing_user.status == "SUSPENDED":
                raise ForbiddenError("Account is suspended", error_code="ACCOUNT_SUSPENDED")

            existing_user.password_hash = hash_password(payload.password)
            if payload.full_name:
                existing_user.full_name = payload.full_name.strip()
            existing_user.status = "ACTIVE"
            existing_user.is_active = True
            existing_user.is_verified = True
            user = existing_user
        else:
            email = str(payload.email) if payload.email else tenant.email
            if not email:
                raise ValidationAppError("Email is required to activate tenant account", error_code="EMAIL_REQUIRED")

            if self.repo.get_user_by_email(email) is not None:
                raise ConflictError("An account with this email already exists", error_code="EMAIL_ALREADY_EXISTS")

            user = self.repo.create_user(
                email=email,
                password_hash=hash_password(payload.password),
                full_name=payload.full_name or tenant.full_name,
                phone=tenant.phone,
                role="TENANT",
                status="ACTIVE",
                is_active=True,
                is_verified=True,
            )
            self.repo.link_tenant_user(tenant_id=tenant.id, user_id=user.id, email=email)

        token_row.used_at = now
        token_row.user_id = user.id

        pair = self._issue_token_pair(
            user=user,
            owner_id=None,
            tenant_id=tenant.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.repo.write_auth_audit_log(
            owner_id=tenant.owner_id,
            actor_user_id=user.id,
            actor_role="TENANT",
            action="TENANT_ACCOUNT_ACTIVATED",
            entity_type="tenants",
            entity_id=tenant.id,
            ip_address=ip_address,
        )
        NotificationService(self.db).notify_user(
            user_id=user.id,
            owner_id=tenant.owner_id,
            notification_type="ACCOUNT_ACTIVATED",
            title="Tenant account activated",
            message="Your PG Connect tenant account is now active.",
            payload={"tenant_id": str(tenant.id)},
            event_key=f"user:{user.id}:tenant_activated:{tenant.id}",
        )
        self.db.commit()
        return pair

    def get_me_from_token(self, access_token: str) -> UserOut:
        payload = decode_access_token(access_token)
        try:
            user_id = uuid.UUID(str(payload["sub"]))
        except ValueError as exc:
            raise UnauthorizedError("Invalid token subject", error_code="INVALID_TOKEN") from exc

        user = self.repo.get_user_by_id(user_id)
        if user is None:
            raise UnauthorizedError("User not found", error_code="INVALID_TOKEN")
        if user.status != "ACTIVE" or not user.is_active:
            raise ForbiddenError("Account is not active", error_code="ACCOUNT_INACTIVE")

        owner_id, tenant_id = self._resolve_role_context(user)
        return UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            role=user.role,
            status=user.status,
            is_verified=user.is_verified,
            owner_id=owner_id,
            tenant_id=tenant_id,
        )
