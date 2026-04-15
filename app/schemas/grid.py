from pydantic import BaseModel
import datetime


class GridStatusOut(BaseModel):
    report_date: datetime.date
    total_installed_mw: float
    total_available_mw: float
    total_dispatched_mw: float
    system_frequency_hz: float | None
    grid_paf_percent: float
    source_report: str

    model_config = {"from_attributes": True}


class GridPlantOut(BaseModel):
    """Combined plant + latest availability for /v1/grid/plants responses."""
    plant_id: int
    neso_code: str
    name: str
    genco: str
    state: str
    fuel_type: str
    status: str
    installed_capacity_mw: float
    # None when no availability record has been ingested yet
    available_capacity_mw: float | None
    paf_percent: float | None
    as_of_date: datetime.date | None
