"""
9lives — Pydantic models (request/response schemas).

These are NOT ORM models. They handle API validation and serialization.
The database is accessed via raw SQL through psycopg3.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, EmailStr, ConfigDict


# ==========================================================================
# CATS
# ==========================================================================

class CatCreate(BaseModel):
    """Request body for POST /cats (intake a new cat)."""
    name: str = Field(..., min_length=1, max_length=100, examples=["Whiskers"])
    breed_id: Optional[int] = Field(None, examples=[1])
    age_years: int = Field(..., ge=0, examples=[3])
    weight_kg: float = Field(..., gt=0, examples=[4.5])
    sex: str = Field(..., pattern="^(MALE|FEMALE)$", examples=["FEMALE"])
    color: Optional[str] = Field(None, max_length=50, examples=["Orange Tabby"])
    microchip_id: Optional[str] = Field(None, max_length=50, examples=["CHIP-00123"])
    notes: Optional[str] = None


class CatResponse(BaseModel):
    """Response body for cat endpoints."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    breed_id: Optional[int]
    breed_name: Optional[str] = None
    age_years: int
    weight_kg: float
    sex: str
    color: Optional[str]
    microchip_id: Optional[str]
    current_status: str
    intake_date: datetime
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime


class CatStatusUpdate(BaseModel):
    """Request body for PATCH /cats/{id}/status."""
    new_status: str = Field(
        ...,
        pattern="^(INTAKE|QUARANTINE|FOSTER_CARE|AVAILABLE|ADOPTED)$",
        examples=["AVAILABLE"],
    )
    changed_by: str = Field(default="staff", max_length=100)
    notes: Optional[str] = None


# ==========================================================================
# FOSTER PARENTS & PLACEMENTS
# ==========================================================================

class FosterParentCreate(BaseModel):
    """Request body for POST /foster-parents."""
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., max_length=255)
    phone: str = Field(..., max_length=20)
    address: Optional[str] = None
    max_capacity: int = Field(default=2, ge=1)


class FosterParentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    email: str
    phone: str
    address: Optional[str]
    max_capacity: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class FosterPlacementCreate(BaseModel):
    """Request body for POST /foster-placements."""
    cat_id: int
    foster_parent_id: int
    notes: Optional[str] = None


class FosterPlacementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cat_id: int
    foster_parent_id: int
    start_date: datetime
    end_date: Optional[datetime]
    notes: Optional[str]
    created_at: datetime


# ==========================================================================
# MEDICAL RECORDS
# ==========================================================================

class MedicalRecordCreate(BaseModel):
    """Request body for POST /medical-records."""
    cat_id: int
    condition: str = Field(..., min_length=1, max_length=200, examples=["Upper respiratory infection"])
    treatment: Optional[str] = Field(None, examples=["Antibiotics 10-day course"])
    veterinarian: Optional[str] = Field(None, max_length=200, examples=["Dr. Smith"])
    requires_quarantine: bool = Field(default=False)
    notes: Optional[str] = None


class MedicalRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cat_id: int
    record_date: datetime
    condition: str
    treatment: Optional[str]
    veterinarian: Optional[str]
    requires_quarantine: bool
    notes: Optional[str]
    created_at: datetime


# ==========================================================================
# ANALYTICS
# ==========================================================================

class StatusBreakdown(BaseModel):
    """Count of cats per status."""
    status: str
    count: int


class AvgStayDuration(BaseModel):
    """Average time spent in each status."""
    status: str
    avg_days: Optional[float]


class FosterUtilization(BaseModel):
    """Foster parent capacity utilization."""
    foster_parent_id: int
    foster_name: str
    max_capacity: int
    active_placements: int
    utilization_pct: float


class MonthlyAdoption(BaseModel):
    """Monthly adoption counts."""
    month: str
    adoptions: int
    cumulative: int


class ShelterStats(BaseModel):
    """Aggregated shelter performance metrics."""
    total_cats: int
    status_breakdown: list[StatusBreakdown]
    avg_stay_by_status: list[AvgStayDuration]
    foster_utilization: list[FosterUtilization]
    monthly_adoptions: list[MonthlyAdoption]
