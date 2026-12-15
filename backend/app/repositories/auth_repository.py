from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.models.auth import OwnerProfile, PasswordResetToken, RefreshToken, User
from app.models.tenant import Tenant
from app.repositories.audit_repository import AuditRepository


class AuthRepository:
    """Database access layer for authentication, tokens, and identity lookups."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_user_by_email(self, email: str) -> User | None:
        stmt = select(User).where(func.lower(User.email) == email.strip().lower())
        return self.db.scalar(stmt)

    def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.db.scalar(select(User).where(User.id == user_id))

    def create_user(
        self,
        *,
        email: str,
        password_hash: str,
        full_name: str,
        phone: str | None,
        role: str,
        status: str,
        is_active: bool,
        is_verified: bool = False,
    ) -> User:
        user = User(
            email=email.strip().lower(),
            password_hash=password_hash,
            full_name=full_name.strip(),
            phone=phone,
            role=role,
            status=status,
            is_active=is_active,
            is_verified=is_verified,
        )
        self.db.add(user)
        self.db.flush()
        return user

    def create_owner_profile(
        self,
        *,
        user_id: uuid.UUID,
        business_name: str,
        city: str | None,
        state: str | None,
        pincode: str | None,
        approval_status: str,
        approved_at: datetime | None = None,
    ) -> OwnerProfile:
        profile = OwnerProfile(
            user_id=user_id,
            business_name=business_name.strip(),
            city=city,
            state=state,
            pincode=pincode,
            approval_status=approval_status,
            approved_at=approved_at,
        )
        self.db.add(profile)
        self.db.flush()
        return profile

    def get_owner_profile_by_user_id(self, user_id: uuid.UUID) -> OwnerProfile | None:
        return self.db.scalar(select(OwnerProfile).where(OwnerProfile.user_id == user_id))

    def get_tenant_by_user_id(self, user_id: uuid.UUID) -> Tenant | None:
        return self.db.scalar(
            select(Tenant)
            .where(Tenant.user_id == user_id)
            .order_by(Tenant.created_at.asc())
            .limit(1)
        )

    def list_tenant_ids_by_user_id(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        return list(
            self.db.scalars(
                select(Tenant.id)
                .where(Tenant.user_id == user_id)
                .order_by(Tenant.created_at.asc())
            ).all()
        )

    def get_tenant_by_id(self, tenant_id: uuid.UUID) -> Tenant | None:
        return self.db.scalar(select(Tenant).where(Tenant.id == tenant_id))

    def link_tenant_user(self, *, tenant_id: uuid.UUID, user_id: uuid.UUID, email: str) -> None:
        self.db.execute(
            text("SELECT fn_link_tenant_user(CAST(:tenant_id AS uuid), CAST(:user_id AS uuid), CAST(:email AS varchar))"),
            {"tenant_id": str(tenant_id), "user_id": str(user_id), "email": email.strip().lower()},
        )

    def create_refresh_token(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
        ip_address: str | None,
        user_agent: str | None,
    ) -> RefreshToken:
        rt = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(rt)
        self.db.flush()
        return rt

    def get_refresh_token_by_hash(self, token_hash: str, *, for_update: bool = False) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        if for_update:
            stmt = stmt.with_for_update()
        return self.db.scalar(stmt)

    def revoke_all_user_refresh_tokens(self, user_id: uuid.UUID) -> None:
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )

    def create_password_reset_token(
        self,
        *,
        user_id: uuid.UUID | None,
        tenant_id: uuid.UUID | None,
        purpose: str,
        token_hash: str,
        expires_at: datetime,
    ) -> PasswordResetToken:
        token_row = PasswordResetToken(
            user_id=user_id,
            tenant_id=tenant_id,
            purpose=purpose,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self.db.add(token_row)
        self.db.flush()
        return token_row

    def invalidate_unused_tokens(self, *, user_id: uuid.UUID, purpose: str) -> None:
        self.db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.purpose == purpose,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=datetime.now(timezone.utc))
        )

    def get_password_reset_token_by_hash(self, token_hash: str, *, purpose: str) -> PasswordResetToken | None:
        return self.db.scalar(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.purpose == purpose,
            )
        )

    def write_auth_audit_log(
        self,
        *,
        owner_id: uuid.UUID | None,
        actor_user_id: uuid.UUID | None,
        actor_role: str | None,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID | None,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> None:
        AuditRepository(self.db).write_log(
            owner_id=owner_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_values=old_values,
            new_values=new_values,
            ip_address=ip_address,
        )
