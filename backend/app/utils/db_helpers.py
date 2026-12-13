import uuid
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session


def get_deposit_balance(session: Session, deposit_id: uuid.UUID) -> Decimal:
    """Return the current ledger balance for a deposit using PostgreSQL fn_get_deposit_balance."""
    result = session.execute(
        text("SELECT fn_get_deposit_balance(:deposit_id)"),
        {"deposit_id": deposit_id},
    ).scalar_one()
    return Decimal(result)
