"""
9lives — Cat API endpoints.

Routes:
    POST   /cats           — Intake a new cat
    GET    /cats           — List cats (optional ?status= filter)
    GET    /cats/{id}      — Cat detail with medical + status history
    PATCH  /cats/{id}/status — Transition cat status (state machine)
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection

from app.core.database import get_db
from app.models.models import CatCreate, CatResponse, CatStatusUpdate
from app.services.cat_service import (
    create_cat,
    get_cat_by_id,
    list_cats,
    update_cat_status,
    get_cat_medical_history,
    get_cat_status_history,
    InvalidTransitionError,
)

router = APIRouter(prefix="/cats", tags=["Cats"])


@router.post("", response_model=CatResponse, status_code=201)
def intake_cat(data: CatCreate, conn: Connection = Depends(get_db)):
    """Intake a new cat into the shelter. Status defaults to INTAKE."""
    try:
        cat = create_cat(conn, data)
        return cat
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=list[CatResponse])
def get_cats(
    status: str | None = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    conn: Connection = Depends(get_db),
):
    """List cats with optional status filter and pagination."""
    return list_cats(conn, status=status, limit=limit, offset=offset)


@router.get("/{cat_id}")
def get_cat(cat_id: int, conn: Connection = Depends(get_db)):
    """Get full cat detail including medical records and status history."""
    cat = get_cat_by_id(conn, cat_id)
    if not cat:
        raise HTTPException(status_code=404, detail=f"Cat #{cat_id} not found.")

    medical = get_cat_medical_history(conn, cat_id)
    history = get_cat_status_history(conn, cat_id)

    return {
        **cat,
        "medical_records": medical,
        "status_history": history,
    }


@router.patch("/{cat_id}/status", response_model=CatResponse)
def transition_cat_status(
    cat_id: int,
    update: CatStatusUpdate,
    conn: Connection = Depends(get_db),
):
    """
    Transition a cat's status. Enforces the state machine:

        INTAKE       → QUARANTINE, AVAILABLE
        QUARANTINE   → AVAILABLE
        FOSTER_CARE  → AVAILABLE, ADOPTED
        AVAILABLE    → FOSTER_CARE, ADOPTED
        ADOPTED      → (terminal)

    Returns 409 Conflict if the transition is invalid.
    """
    try:
        updated = update_cat_status(conn, cat_id, update)
        if not updated:
            raise HTTPException(status_code=404, detail=f"Cat #{cat_id} not found.")
        return updated
    except InvalidTransitionError as e:
        raise HTTPException(status_code=409, detail=str(e))
