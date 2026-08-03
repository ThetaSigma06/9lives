"""
9lives — Medical records API endpoints.

Routes:
    POST /medical-records — Add a medical record (may trigger auto-quarantine via PG trigger)
"""

from fastapi import APIRouter, Depends, HTTPException
from psycopg import Connection
from psycopg.rows import dict_row

from app.core.database import get_db
from app.models.models import MedicalRecordCreate, MedicalRecordResponse

router = APIRouter(prefix="/medical-records", tags=["Medical Records"])


@router.post("", response_model=MedicalRecordResponse, status_code=201)
def add_medical_record(
    data: MedicalRecordCreate,
    conn: Connection = Depends(get_db),
):
    """
    Add a veterinary medical record for a cat.

    If `requires_quarantine` is True, the PostgreSQL trigger
    `trg_medical_auto_quarantine` will automatically:
    1. Set the cat's status to QUARANTINE
    2. Log the transition in status_history

    The API returns the created medical record. Check the cat's status
    via GET /cats/{id} to confirm the quarantine was applied.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        # Verify cat exists
        cur.execute("SELECT id FROM cats WHERE id = %s", (data.cat_id,))
        if not cur.fetchone():
            raise HTTPException(
                status_code=404,
                detail=f"Cat #{data.cat_id} not found.",
            )

        # Insert the medical record — the PG trigger handles quarantine
        cur.execute(
            """
            INSERT INTO medical_records
                (cat_id, condition, treatment, veterinarian, requires_quarantine, notes)
            VALUES (%(cat_id)s, %(condition)s, %(treatment)s, %(veterinarian)s,
                    %(requires_quarantine)s, %(notes)s)
            RETURNING *
            """,
            data.model_dump(),
        )
        record = cur.fetchone()
        conn.commit()
        return record
