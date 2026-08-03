"""
9lives — Cat service layer.

Handles state machine validation, status transitions, and audit logging.
All business rules enforced here instead of database triggers.
"""

from psycopg import Connection
from psycopg.rows import dict_row

from app.models.models import CatCreate, CatStatusUpdate


# ---------------------------------------------------------------------------
# State machine: maps each status to its allowed next-states.
# ADOPTED is terminal — no transitions out.
# ---------------------------------------------------------------------------
VALID_TRANSITIONS: dict[str, list[str]] = {
    "INTAKE":       ["QUARANTINE", "AVAILABLE"],
    "QUARANTINE":   ["AVAILABLE"],
    "FOSTER_CARE":  ["AVAILABLE", "ADOPTED"],
    "AVAILABLE":    ["FOSTER_CARE", "ADOPTED"],
    "ADOPTED":      [],
}


class InvalidTransitionError(Exception):
    """Raised when a cat status transition violates the state machine."""

    def __init__(self, cat_id: int, old_status: str, new_status: str):
        self.cat_id = cat_id
        self.old_status = old_status
        self.new_status = new_status
        allowed = VALID_TRANSITIONS.get(old_status, [])
        super().__init__(
            f"Invalid transition for cat #{cat_id}: "
            f"{old_status} → {new_status}. "
            f"Allowed transitions from {old_status}: {allowed}"
        )


def create_cat(conn: Connection, data: CatCreate) -> dict:
    """
    Insert a new cat with INTAKE status.
    Also logs the initial status in the audit table.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO cats (name, breed_id, age_years, weight_kg, sex, color, microchip_id, notes)
            VALUES (%(name)s, %(breed_id)s, %(age_years)s, %(weight_kg)s,
                    %(sex)s, %(color)s, %(microchip_id)s, %(notes)s)
            RETURNING *
            """,
            data.model_dump(),
        )
        cat = cur.fetchone()

        # Log the initial intake in status_history
        cur.execute(
            """
            INSERT INTO status_history (cat_id, old_status, new_status, changed_by, notes)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (cat["id"], "INTAKE", "INTAKE", "system", "Initial intake"),
        )
        conn.commit()
        return cat


def get_cat_by_id(conn: Connection, cat_id: int) -> dict | None:
    """Fetch a single cat by ID, including breed name."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT c.*, b.name AS breed_name
            FROM cats c
            LEFT JOIN breeds b ON c.breed_id = b.id
            WHERE c.id = %s
            """,
            (cat_id,),
        )
        return cur.fetchone()


def list_cats(
    conn: Connection,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    """List cats with optional status filter and pagination."""
    with conn.cursor(row_factory=dict_row) as cur:
        if status:
            cur.execute(
                """
                SELECT c.*, b.name AS breed_name
                FROM cats c
                LEFT JOIN breeds b ON c.breed_id = b.id
                WHERE c.current_status = %s
                ORDER BY c.intake_date DESC
                LIMIT %s OFFSET %s
                """,
                (status, limit, offset),
            )
        else:
            cur.execute(
                """
                SELECT c.*, b.name AS breed_name
                FROM cats c
                LEFT JOIN breeds b ON c.breed_id = b.id
                ORDER BY c.intake_date DESC
                LIMIT %s OFFSET %s
                """,
                (limit, offset),
            )
        return cur.fetchall()


def update_cat_status(
    conn: Connection,
    cat_id: int,
    update: CatStatusUpdate,
) -> dict:
    """
    Transition a cat's status with state machine validation.

    1. Fetch current status
    2. Validate transition against VALID_TRANSITIONS
    3. Update the cat record
    4. Log the transition in status_history (audit)
    5. Commit the transaction
    """
    with conn.cursor(row_factory=dict_row) as cur:
        # Step 1: Get current status (with row lock to prevent race conditions)
        cur.execute(
            "SELECT id, current_status FROM cats WHERE id = %s FOR UPDATE",
            (cat_id,),
        )
        cat = cur.fetchone()
        if not cat:
            return None

        old_status = cat["current_status"]
        new_status = update.new_status

        # Step 2: Validate the transition
        allowed = VALID_TRANSITIONS.get(old_status, [])
        if new_status not in allowed:
            raise InvalidTransitionError(cat_id, old_status, new_status)

        # Step 3: Update the cat
        cur.execute(
            """
            UPDATE cats
            SET current_status = %s, updated_at = NOW()
            WHERE id = %s
            RETURNING *
            """,
            (new_status, cat_id),
        )
        updated_cat = cur.fetchone()

        # Step 4: Audit log
        cur.execute(
            """
            INSERT INTO status_history (cat_id, old_status, new_status, changed_by, notes)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (cat_id, old_status, new_status, update.changed_by, update.notes),
        )

        conn.commit()
        return updated_cat


def get_cat_medical_history(conn: Connection, cat_id: int) -> list[dict]:
    """Fetch all medical records for a cat, newest first."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM medical_records
            WHERE cat_id = %s
            ORDER BY record_date DESC
            """,
            (cat_id,),
        )
        return cur.fetchall()


def get_cat_status_history(conn: Connection, cat_id: int) -> list[dict]:
    """Fetch the full status audit trail for a cat."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM status_history
            WHERE cat_id = %s
            ORDER BY changed_at ASC
            """,
            (cat_id,),
        )
        return cur.fetchall()
