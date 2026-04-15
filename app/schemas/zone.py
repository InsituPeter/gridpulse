from pydantic import BaseModel, field_validator
import datetime


class ZoneStatusOut(BaseModel):
    state: str
    disco: str
    supply_hours_today: float
    service_band: str
    as_of_date: datetime.date


class ZoneBandOut(BaseModel):
    state: str
    disco: str
    service_band: str
    min_hours_per_day: float
    as_of_date: datetime.date


class ZoneHistoryOut(BaseModel):
    state: str
    date: datetime.date
    supply_hours: float
    service_band: str


class OutageReportIn(BaseModel):
    state: str
    lga: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    outage_started_at: datetime.datetime
    duration_hours: float | None = None
    note: str | None = None

    @field_validator("state")
    @classmethod
    def normalise_state(cls, v: str) -> str:
        return v.strip().title()


class OutageReportOut(BaseModel):
    id: int
    state: str
    outage_started_at: datetime.datetime
    submitted_at: datetime.datetime
    message: str


class OutageFeedOut(BaseModel):
    id: int
    state: str
    lga: str | None
    outage_started_at: datetime.datetime
    duration_hours: float | None
    verified: bool
