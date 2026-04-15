from pydantic import BaseModel
import datetime


class AvailabilityOut(BaseModel):
    id: int
    plant_id: int
    plant_name: str
    neso_code: str
    report_date: datetime.date
    installed_capacity_mw: float
    available_capacity_mw: float
    paf_percent: float
    source_report: str

    model_config = {"from_attributes": True}


class AvailabilitySummary(BaseModel):
    """Aggregate PAF across all plants for a given period."""
    period_start: datetime.date
    period_end: datetime.date
    total_installed_mw: float
    avg_available_mw: float
    avg_paf_percent: float
    plant_count: int
