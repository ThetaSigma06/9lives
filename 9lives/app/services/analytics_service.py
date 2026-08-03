"""
9lives — Analytics service layer.

Advanced SQL queries using CTEs and window functions to produce
shelter performance metrics. All queries are raw SQL executed via psycopg3.
"""

from psycopg import Connection
from psycopg.rows import dict_row


def get_shelter_stats(conn: Connection) -> dict:
    """
    Aggregate shelter statistics in a single service call.

    Returns:
        - total_cats: total count of all cats in the system
        - status_breakdown: count per status
        - avg_stay_by_status: average days spent in each status (via window functions)
        - foster_utilization: per-foster-parent capacity usage
        - monthly_adoptions: monthly adoption trend with cumulative total
    """
    with conn.cursor(row_factory=dict_row) as cur:

        # -- Total cats --
        cur.execute("SELECT COUNT(*) AS total FROM cats")
        total_cats = cur.fetchone()["total"]

        # -- Status breakdown --
        cur.execute(
            """
            SELECT current_status AS status, COUNT(*) AS count
            FROM cats
            GROUP BY current_status
            ORDER BY count DESC
            """
        )
        status_breakdown = cur.fetchall()

        # -- Average stay duration per status --
        # Uses a CTE to compute time between consecutive status transitions
        # via the LAG() window function, then averages by status.
        cur.execute(
            """
            WITH transitions AS (
                SELECT
                    cat_id,
                    new_status,
                    changed_at,
                    LAG(changed_at) OVER (
                        PARTITION BY cat_id ORDER BY changed_at
                    ) AS prev_changed_at
                FROM status_history
            ),
            durations AS (
                SELECT
                    new_status AS status,
                    EXTRACT(EPOCH FROM (changed_at - prev_changed_at)) / 86400.0 AS days_in_status
                FROM transitions
                WHERE prev_changed_at IS NOT NULL
            )
            SELECT
                status,
                ROUND(AVG(days_in_status)::NUMERIC, 2) AS avg_days
            FROM durations
            GROUP BY status
            ORDER BY avg_days DESC
            """
        )
        avg_stay = cur.fetchall()

        # -- Foster utilization --
        # Shows each active foster parent's capacity vs current placements.
        cur.execute(
            """
            SELECT
                fp.id AS foster_parent_id,
                fp.first_name || ' ' || fp.last_name AS foster_name,
                fp.max_capacity,
                COUNT(fpl.id) FILTER (WHERE fpl.end_date IS NULL) AS active_placements,
                ROUND(
                    COUNT(fpl.id) FILTER (WHERE fpl.end_date IS NULL) * 100.0
                    / fp.max_capacity, 1
                ) AS utilization_pct
            FROM foster_parents fp
            LEFT JOIN foster_placements fpl ON fp.id = fpl.foster_parent_id
            WHERE fp.is_active = TRUE
            GROUP BY fp.id, fp.first_name, fp.last_name, fp.max_capacity
            ORDER BY utilization_pct DESC
            """
        )
        foster_util = cur.fetchall()

        # -- Monthly adoption trend with cumulative sum --
        # Uses a CTE + SUM() window function for running total.
        cur.execute(
            """
            WITH monthly AS (
                SELECT
                    TO_CHAR(changed_at, 'YYYY-MM') AS month,
                    COUNT(*) AS adoptions
                FROM status_history
                WHERE new_status = 'ADOPTED'
                GROUP BY TO_CHAR(changed_at, 'YYYY-MM')
                ORDER BY month
            )
            SELECT
                month,
                adoptions,
                SUM(adoptions) OVER (ORDER BY month) AS cumulative
            FROM monthly
            """
        )
        monthly_adoptions = cur.fetchall()

        return {
            "total_cats": total_cats,
            "status_breakdown": status_breakdown,
            "avg_stay_by_status": avg_stay,
            "foster_utilization": foster_util,
            "monthly_adoptions": monthly_adoptions,
        }
