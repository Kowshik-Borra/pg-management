from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.rls import clear_rls_context

settings = get_settings()

# pool_pre_ping checks stale connections before handing them out from the pool.
engine = create_engine(
    settings.database_url,
    echo=settings.db_echo,
    pool_pre_ping=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session, reset transaction-local RLS context, and close cleanly."""
    db = SessionLocal()
    try:
        yield db
    finally:
        try:
            clear_rls_context(db)
            db.rollback()
        except Exception:
            pass
        db.close()


def check_db_connection() -> str:
    """Verify PostgreSQL connectivity and return the server version string."""
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version()")).scalar_one()
    return str(version)
