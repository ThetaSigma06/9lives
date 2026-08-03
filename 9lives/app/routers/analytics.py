"""
9lives — Analytics API endpoints.

Routes:
    GET /analytics/shelter-stats — Aggregated shelter performance metrics
"""

from fastapi import APIRouter, Depends
from psycopg import Connection

from app.core.database import get_db
from app.models.models import ShelterStats
from app.services.analytics_service import get_shelter_stats

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/shelter-stats", response_model=ShelterStats)
def shelter_stats(conn: Connection = Depends(get_db)):
    """
    Returns aggregated shelter performance metrics:

    - **status_breakdown**: Count of cats per status
    - **avg_stay_by_status**: Average days spent in each status
      (computed via CTE + LAG window function over status_history)
    - **foster_utilization**: Per-foster-parent capacity usage
    - **monthly_adoptions**: Monthly adoption trend with cumulative sum
      (computed via SUM() OVER window function)
    """
    return get_shelter_stats(conn)
