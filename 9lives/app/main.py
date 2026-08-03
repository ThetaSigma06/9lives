"""
9lives — Feline Rescue & Adoption Management Engine

FastAPI application entry point.
"""

from contextlib import contextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.database import pool
from app.routers import cats, foster, medical, analytics


# ---------------------------------------------------------------------------
# Application lifespan: open/close the psycopg3 connection pool
# ---------------------------------------------------------------------------
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the connection pool on startup, close on shutdown."""
    pool.open()
    yield
    pool.close()


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------
app = FastAPI(
    title="9lives",
    description=(
        "Feline Rescue & Adoption Management Engine — "
        "tracks cats through INTAKE → QUARANTINE → FOSTER_CARE → AVAILABLE → ADOPTED"
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Register routers
# ---------------------------------------------------------------------------
app.include_router(cats.router)
app.include_router(foster.router)
app.include_router(medical.router)
app.include_router(analytics.router)


@app.get("/", tags=["Health"])
def root():
    """Health check endpoint."""
    return {
        "service": "9lives",
        "status": "healthy",
        "version": "1.0.0",
    }
