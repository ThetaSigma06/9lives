"""
9lives — Foster placement API endpoints.

Routes:
    POST   /foster-placements           — Place a cat into foster care
    DELETE /foster-placements/{id}       — End an active foster placement
    GET    /foster-parents               — List foster parents with utilization
"""

from fastapi import APIRouter, Depends, HTTPException
from psycopg import Connection

from app.core.database import get_db
from app.models.models import (
    FosterPlacementCreate,
    FosterPlacementResponse,
    FosterParentResponse,
)
from app.services.foster_service import (
    create_foster_placement,
    end_foster_placement,
    list_foster_parents,
    FosterCapacityExceededError,
    CatAlreadyPlacedError,
)

router = APIRouter(tags=["Foster"])


@router.post(
    "/foster-placements",
    response_model=FosterPlacementResponse,
    status_code=201,
)
def place_cat_in_foster(
    data: FosterPlacementCreate,
    conn: Connection = Depends(get_db),
):
    """
    Place a cat into foster care.

    Validates:
    - Cat exists and is AVAILABLE
    - Foster parent exists and is active
    - Cat is not already in an active placement (double-placement prevention)
    - Foster parent has remaining capacity

    Returns 409 Conflict on capacity or double-placement violations.
    """
    try:
        placement = create_foster_placement(conn, data)
        return placement
    except (FosterCapacityExceededError, CatAlreadyPlacedError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/foster-placements/{placement_id}")
def remove_foster_placement(
    placement_id: int,
    conn: Connection = Depends(get_db),
):
    """End an active foster placement and return the cat to AVAILABLE."""
    placement = end_foster_placement(conn, placement_id)
    if not placement:
        raise HTTPException(
            status_code=404,
            detail=f"Active placement #{placement_id} not found.",
        )
    return {"message": "Placement ended.", "placement": placement}


@router.get("/foster-parents", response_model=list[FosterParentResponse])
def get_foster_parents(conn: Connection = Depends(get_db)):
    """List all active foster parents with their current placement counts."""
    return list_foster_parents(conn)
