"""
9lives — Foster service layer.

Handles foster parent management, placement logic with capacity
validation, and double-placement prevention.
"""

from psycopg import Connection
from psycopg.rows import dict_row

from app.models.models import FosterPlacementCreate


class FosterCapacityExceededError(Exception):
    """Raised when a foster parent has no remaining capacity."""

    def __init__(self, foster_parent_id: int, max_capacity: int, current_count: int):
        self.foster_parent_id = foster_parent_id
        self.max_capacity = max_capacity
        self.current_count = current_count
        super().__init__(
            f"Foster parent #{foster_parent_id} is at capacity: "
            f"{current_count}/{max_capacity} active placements."
        )


class CatAlreadyPlacedError(Exception):
    """Raised when a cat already has an active foster placement."""

    def __init__(self, cat_id: int, existing_foster_id: int):
        self.cat_id = cat_id
        self.existing_foster_id = existing_foster_id
        super().__init__(
            f"Cat #{cat_id} already has an active foster placement "
            f"with foster parent #{existing_foster_id}."
        )


def create_foster_placement(conn: Connection, data: FosterPlacementCreate) -> dict:
    """
    Place a cat into foster care with capacity and double-placement checks.

    1. Verify cat exists and is in AVAILABLE status
    2. Verify foster parent exists and is active
    3. Check for double-placement (cat already has active placement)
    4. Check foster parent capacity
    5. Insert placement record
    6. Update cat status to FOSTER_CARE + log audit
    """
    with conn.cursor(row_factory=dict_row) as cur:
        # Step 1: Verify cat exists and is AVAILABLE
        cur.execute(
            "SELECT id, current_status FROM cats WHERE id = %s FOR UPDATE",
            (data.cat_id,),
        )
        cat = cur.fetchone()
        if not cat:
            raise ValueError(f"Cat #{data.cat_id} not found.")
        if cat["current_status"] != "AVAILABLE":
            raise ValueError(
                f"Cat #{data.cat_id} is not AVAILABLE for foster placement "
                f"(current status: {cat['current_status']})."
            )

        # Step 2: Verify foster parent exists and is active
        cur.execute(
            "SELECT id, max_capacity, is_active FROM foster_parents WHERE id = %s FOR UPDATE",
            (data.foster_parent_id,),
        )
        foster = cur.fetchone()
        if not foster:
            raise ValueError(f"Foster parent #{data.foster_parent_id} not found.")
        if not foster["is_active"]:
            raise ValueError(f"Foster parent #{data.foster_parent_id} is inactive.")

        # Step 3: Double-placement check
        cur.execute(
            """
            SELECT foster_parent_id FROM foster_placements
            WHERE cat_id = %s AND end_date IS NULL
            """,
            (data.cat_id,),
        )
        existing = cur.fetchone()
        if existing:
            raise CatAlreadyPlacedError(data.cat_id, existing["foster_parent_id"])

        # Step 4: Capacity check
        cur.execute(
            """
            SELECT COUNT(*) AS active_count FROM foster_placements
            WHERE foster_parent_id = %s AND end_date IS NULL
            """,
            (data.foster_parent_id,),
        )
        count_row = cur.fetchone()
        active_count = count_row["active_count"]
        if active_count >= foster["max_capacity"]:
            raise FosterCapacityExceededError(
                data.foster_parent_id, foster["max_capacity"], active_count
            )

        # Step 5: Insert placement
        cur.execute(
            """
            INSERT INTO foster_placements (cat_id, foster_parent_id, notes)
            VALUES (%s, %s, %s)
            RETURNING *
            """,
            (data.cat_id, data.foster_parent_id, data.notes),
        )
        placement = cur.fetchone()

        # Step 6: Update cat status to FOSTER_CARE + audit
        cur.execute(
            """
            UPDATE cats SET current_status = 'FOSTER_CARE', updated_at = NOW()
            WHERE id = %s
            """,
            (data.cat_id,),
        )
        cur.execute(
            """
            INSERT INTO status_history (cat_id, old_status, new_status, changed_by, notes)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (data.cat_id, "AVAILABLE", "FOSTER_CARE", "system",
             f"Placed with foster parent #{data.foster_parent_id}"),
        )

        conn.commit()
        return placement


def end_foster_placement(conn: Connection, placement_id: int) -> dict | None:
    """
    End an active foster placement and return the cat to AVAILABLE.
    """
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE foster_placements SET end_date = NOW()
            WHERE id = %s AND end_date IS NULL
            RETURNING *
            """,
            (placement_id,),
        )
        placement = cur.fetchone()
        if not placement:
            return None

        # Return cat to AVAILABLE
        cur.execute(
            """
            UPDATE cats SET current_status = 'AVAILABLE', updated_at = NOW()
            WHERE id = %s
            """,
            (placement["cat_id"],),
        )
        cur.execute(
            """
            INSERT INTO status_history (cat_id, old_status, new_status, changed_by, notes)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (placement["cat_id"], "FOSTER_CARE", "AVAILABLE", "system",
             f"Foster placement #{placement_id} ended"),
        )

        conn.commit()
        return placement


def list_foster_parents(conn: Connection, active_only: bool = True) -> list[dict]:
    """List foster parents with their current active placement counts."""
    with conn.cursor(row_factory=dict_row) as cur:
        query = """
            SELECT fp.*,
                   COUNT(fpl.id) FILTER (WHERE fpl.end_date IS NULL) AS active_placements
            FROM foster_parents fp
            LEFT JOIN foster_placements fpl ON fp.id = fpl.foster_parent_id
        """
        if active_only:
            query += " WHERE fp.is_active = TRUE"
        query += " GROUP BY fp.id ORDER BY fp.last_name, fp.first_name"

        cur.execute(query)
        return cur.fetchall()
