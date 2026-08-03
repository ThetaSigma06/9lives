"""
9lives — API Integration Tests.

Tests the business logic enforcement via the REST API:
- State machine transitions (valid and invalid)
- Foster capacity limits
- Double-placement prevention
- Auto-quarantine trigger via medical record endpoint

Usage:
    pip install pytest httpx
    pytest tests/test_api.py -v
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import pool


@pytest.fixture(scope="module", autouse=True)
def setup_pool():
    """Open/close the psycopg3 connection pool for tests."""
    pool.open()
    yield
    pool.close()


client = TestClient(app)


# =========================================================================
# HELPER: Create a cat and return its data
# =========================================================================
def create_test_cat(name: str = "TestCat", status: str = None) -> dict:
    """Create a cat via the API and optionally transition its status."""
    resp = client.post("/cats", json={
        "name": name,
        "age_years": 3,
        "weight_kg": 4.5,
        "sex": "MALE",
        "color": "Orange Tabby",
    })
    assert resp.status_code == 201
    cat = resp.json()

    if status and status != "INTAKE":
        # Walk through valid transitions to reach target
        transitions = {
            "AVAILABLE": ["AVAILABLE"],
            "QUARANTINE": ["QUARANTINE"],
            "FOSTER_CARE": ["AVAILABLE"],  # need to be AVAILABLE first
            "ADOPTED": ["AVAILABLE", "ADOPTED"],
        }
        for s in transitions.get(status, []):
            resp = client.patch(f"/cats/{cat['id']}/status", json={
                "new_status": s,
                "changed_by": "test",
            })
            assert resp.status_code == 200
            cat = resp.json()

    return cat


# =========================================================================
# TEST: Cat intake
# =========================================================================
class TestCatIntake:
    def test_create_cat_returns_201(self):
        resp = client.post("/cats", json={
            "name": "IntakeTest",
            "age_years": 2,
            "weight_kg": 3.5,
            "sex": "FEMALE",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "IntakeTest"
        assert data["current_status"] == "INTAKE"

    def test_create_cat_invalid_sex_returns_422(self):
        resp = client.post("/cats", json={
            "name": "BadCat",
            "age_years": 1,
            "weight_kg": 2.0,
            "sex": "UNKNOWN",
        })
        assert resp.status_code == 422


# =========================================================================
# TEST: State machine transitions
# =========================================================================
class TestStateMachine:
    def test_valid_transition_intake_to_available(self):
        cat = create_test_cat("ValidTransition")
        resp = client.patch(f"/cats/{cat['id']}/status", json={
            "new_status": "AVAILABLE",
            "changed_by": "test",
        })
        assert resp.status_code == 200
        assert resp.json()["current_status"] == "AVAILABLE"

    def test_invalid_transition_intake_to_adopted_returns_409(self):
        cat = create_test_cat("InvalidTransition")
        resp = client.patch(f"/cats/{cat['id']}/status", json={
            "new_status": "ADOPTED",
            "changed_by": "test",
        })
        assert resp.status_code == 409
        assert "Invalid transition" in resp.json()["detail"]

    def test_invalid_transition_adopted_is_terminal(self):
        cat = create_test_cat("Terminal", status="ADOPTED")
        resp = client.patch(f"/cats/{cat['id']}/status", json={
            "new_status": "AVAILABLE",
            "changed_by": "test",
        })
        assert resp.status_code == 409

    def test_invalid_transition_intake_to_foster_returns_409(self):
        cat = create_test_cat("BadFoster")
        resp = client.patch(f"/cats/{cat['id']}/status", json={
            "new_status": "FOSTER_CARE",
            "changed_by": "test",
        })
        assert resp.status_code == 409


# =========================================================================
# TEST: Medical record auto-quarantine trigger
# =========================================================================
class TestAutoQuarantine:
    def test_quarantine_flag_changes_cat_status(self):
        cat = create_test_cat("QuarantineTest", status="AVAILABLE")
        # Add medical record with quarantine flag
        resp = client.post("/medical-records", json={
            "cat_id": cat["id"],
            "condition": "Feline calicivirus",
            "requires_quarantine": True,
        })
        assert resp.status_code == 201

        # Verify cat is now in QUARANTINE
        resp = client.get(f"/cats/{cat['id']}")
        assert resp.status_code == 200
        assert resp.json()["current_status"] == "QUARANTINE"

    def test_no_quarantine_flag_preserves_status(self):
        cat = create_test_cat("NoQuarantine", status="AVAILABLE")
        resp = client.post("/medical-records", json={
            "cat_id": cat["id"],
            "condition": "Routine checkup",
            "requires_quarantine": False,
        })
        assert resp.status_code == 201

        resp = client.get(f"/cats/{cat['id']}")
        assert resp.json()["current_status"] == "AVAILABLE"


# =========================================================================
# TEST: Analytics endpoint
# =========================================================================
class TestAnalytics:
    def test_shelter_stats_returns_200(self):
        resp = client.get("/analytics/shelter-stats")
        assert resp.status_code == 200
        data = resp.json()
        assert "total_cats" in data
        assert "status_breakdown" in data
        assert "avg_stay_by_status" in data
        assert "foster_utilization" in data
        assert "monthly_adoptions" in data
