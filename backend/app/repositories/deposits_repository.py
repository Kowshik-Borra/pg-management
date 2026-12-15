from collections.abc import Sequence
from decimal import Decimal
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.finance import Deposit, DepositTransaction
from app.models.tenant import BedAllocation
from app.repositories.base import OwnerScopedRepository
from app.utils.db_helpers import get_deposit_balance


class DepositRepository(OwnerScopedRepository[Deposit]):
    """Data-access layer for security deposits and append-only deposit transactions."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Deposit)
        self.allocations = OwnerScopedRepository(db, BedAllocation)

    def get_by_allocation_id(self, owner_id: uuid.UUID, allocation_id: uuid.UUID) -> Deposit | None:
        return self.db.scalar(
            select(Deposit).where(Deposit.owner_id == owner_id, Deposit.allocation_id == allocation_id)
        )

    def get_deposit_for_update_or_404(self, deposit_id: uuid.UUID, owner_id: uuid.UUID) -> Deposit:
        dep = self.db.scalar(
            select(Deposit)
            .where(Deposit.id == deposit_id, Deposit.owner_id == owner_id)
            .with_for_update()
        )
        if dep is None:
            raise NotFoundError("Deposit not found")
        return dep

    def get_balance(self, deposit_id: uuid.UUID) -> Decimal:
        return get_deposit_balance(self.db, deposit_id)

    def list_deposits(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        tenant_id: uuid.UUID | None = None,
    ) -> tuple[list[Deposit], int]:
        stmt = self.scoped_select(owner_id)
        if property_id is not None:
            stmt = stmt.where(Deposit.property_id == property_id)
        if tenant_id is not None:
            stmt = stmt.where(Deposit.tenant_id == tenant_id)
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(stmt.order_by(Deposit.created_at.desc()).offset(offset).limit(limit)).all()
        )
        return items, total

    def list_transactions(self, owner_id: uuid.UUID, deposit_id: uuid.UUID) -> list[DepositTransaction]:
        return list(
            self.db.scalars(
                select(DepositTransaction)
                .where(
                    DepositTransaction.owner_id == owner_id,
                    DepositTransaction.deposit_id == deposit_id,
                )
                .order_by(DepositTransaction.occurred_at.asc(), DepositTransaction.created_at.asc())
            ).all()
        )

    def list_deposits_for_tenant(self, tenant_id: uuid.UUID | Sequence[uuid.UUID]) -> list[Deposit]:
        tids = [tenant_id] if isinstance(tenant_id, uuid.UUID) else list(tenant_id)
        if not tids:
            return []
        return list(
            self.db.scalars(
                select(Deposit).where(Deposit.tenant_id.in_(tids)).order_by(Deposit.created_at.desc())
            ).all()
        )
