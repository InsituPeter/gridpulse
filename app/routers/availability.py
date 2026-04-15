from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func  # func used by summary aggregate
from sqlalchemy.ext.asyncio import AsyncSession
import datetime

from app.auth.api_keys import get_current_key
from app.database import get_db
from app.models.api_key import ApiKey
from app.models.availability import PlantAvailability
from app.models.plant import Plant
from app.schemas.availability import AvailabilityOut, AvailabilitySummary

router = APIRouter(prefix="/availability", tags=["Availability"])


def _build_out(row: PlantAvailability) -> AvailabilityOut:
    return AvailabilityOut(
        id=row.id,
        plant_id=row.plant_id,
        plant_name=row.plant.name,
        neso_code=row.plant.neso_code,
        report_date=row.report_date,
        installed_capacity_mw=row.installed_capacity_mw,
        available_capacity_mw=row.available_capacity_mw,
        paf_percent=row.paf_percent,
        source_report=row.source_report,
    )


@router.get("/summary", response_model=AvailabilitySummary)
async def availability_summary(
    start: datetime.date = Query(..., description="Start date (YYYY-MM-DD)"),
    end: datetime.date = Query(..., description="End date (YYYY-MM-DD)"),
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Aggregate Plant Availability Factor across all plants for a date range.
    Mirrors the figures published in NERC quarterly reports.
    """
    if end < start:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="end must be >= start")

    result = await db.execute(
        select(
            func.sum(PlantAvailability.installed_capacity_mw).label("total_installed"),
            func.avg(PlantAvailability.available_capacity_mw).label("avg_available"),
            func.avg(PlantAvailability.paf_percent).label("avg_paf"),
            func.count(func.distinct(PlantAvailability.plant_id)).label("plant_count"),
        ).where(
            PlantAvailability.report_date >= start,
            PlantAvailability.report_date <= end,
        )
    )
    row = result.one()
    if row.plant_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No data for that range.")

    return AvailabilitySummary(
        period_start=start,
        period_end=end,
        total_installed_mw=row.total_installed or 0,
        avg_available_mw=row.avg_available or 0,
        avg_paf_percent=row.avg_paf or 0,
        plant_count=row.plant_count,
    )


@router.get("", response_model=list[AvailabilityOut])
async def get_availability(
    neso_code: str | None = Query(None, description="Filter by plant NESO code"),
    start: datetime.date | None = Query(None),
    end: datetime.date | None = Query(None),
    limit: int = Query(90, le=365),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Query plant availability records with optional plant and date filters.
    Defaults to the last 90 records if no date range given.
    """
    q = select(PlantAvailability).join(PlantAvailability.plant)

    if neso_code:
        q = q.where(Plant.neso_code == neso_code)
    if start:
        q = q.where(PlantAvailability.report_date >= start)
    if end:
        q = q.where(PlantAvailability.report_date <= end)

    q = q.order_by(PlantAvailability.report_date.desc()).limit(limit).offset(offset)
    result = await db.execute(q)
    rows = result.scalars().all()
    return [_build_out(r) for r in rows]
