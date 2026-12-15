"""Phase 5 email verification tokens: allow EMAIL_VERIFICATION purpose in password_reset_tokens.

Revision ID: 0012_email_verification_tokens
Revises: 0011_tenant_owner_multi_rel
Create Date: 2026-12-15 13:05:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0012_email_verification_tokens"
down_revision: Union[str, Sequence[str], None] = "0011_tenant_owner_multi_rel"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_password_reset_tokens_password_reset_tokens_target",
        "password_reset_tokens",
        type_="check",
    )
    op.drop_constraint(
        "ck_password_reset_tokens_password_reset_tokens_purpose",
        "password_reset_tokens",
        type_="check",
    )
    op.create_check_constraint(
        "ck_password_reset_tokens_password_reset_tokens_purpose",
        "password_reset_tokens",
        "purpose IN ('PASSWORD_RESET', 'TENANT_ACTIVATION', 'EMAIL_VERIFICATION')",
    )
    op.create_check_constraint(
        "ck_password_reset_tokens_password_reset_tokens_target",
        "password_reset_tokens",
        "(purpose IN ('PASSWORD_RESET', 'EMAIL_VERIFICATION') AND user_id IS NOT NULL) OR "
        "(purpose = 'TENANT_ACTIVATION' AND (user_id IS NOT NULL OR tenant_id IS NOT NULL))",
    )


def downgrade() -> None:
    op.execute("DELETE FROM password_reset_tokens WHERE purpose = 'EMAIL_VERIFICATION';")
    op.drop_constraint(
        "ck_password_reset_tokens_password_reset_tokens_target",
        "password_reset_tokens",
        type_="check",
    )
    op.drop_constraint(
        "ck_password_reset_tokens_password_reset_tokens_purpose",
        "password_reset_tokens",
        type_="check",
    )
    op.create_check_constraint(
        "ck_password_reset_tokens_password_reset_tokens_purpose",
        "password_reset_tokens",
        "purpose IN ('PASSWORD_RESET', 'TENANT_ACTIVATION')",
    )
    op.create_check_constraint(
        "ck_password_reset_tokens_password_reset_tokens_target",
        "password_reset_tokens",
        "(purpose = 'PASSWORD_RESET' AND user_id IS NOT NULL) OR "
        "(purpose = 'TENANT_ACTIVATION' AND (user_id IS NOT NULL OR tenant_id IS NOT NULL))",
    )
