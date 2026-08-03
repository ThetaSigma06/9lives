"""
9lives — psycopg3 connection pool management.

Provides a synchronous connection pool and a FastAPI dependency
that yields a connection per request.
"""

from contextlib import contextmanager
from typing import Generator

from psycopg_pool import ConnectionPool

from app.core.config import settings

# ---------------------------------------------------------------------------
# Connection pool — created once at module import, reused across requests.
# min_size=2 keeps 2 warm connections; max_size=10 caps concurrency.
# ---------------------------------------------------------------------------
pool = ConnectionPool(
    conninfo=settings.database_url,
    min_size=2,
    max_size=10,
    open=False,  # opened explicitly in lifespan
)


def get_db():
    """
    FastAPI dependency: yields a psycopg3 connection from the pool.

    Usage in routers:
        @router.post("/cats")
        def create_cat(conn = Depends(get_db)):
            ...
    """
    with pool.connection() as conn:
        yield conn
