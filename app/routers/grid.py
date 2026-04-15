from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.orm import outerjoin
from sqlalchemy.ext.asyncio import AsyncSession
import datetime

from app.auth.api_keys import get_current_key
from app.database import get_db
from app.models.api_key import ApiKey
from app.models.availability import PlantAvailability
from app.models.grid_event import GridEvent, EventType
from app.models.grid_status import GridStatus
from app.models.plant import Plant, FuelType, PlantStatus
from app.schemas.grid import GridStatusOut, GridPlantOut

router = APIRouter(prefix="/grid", tags=["Grid"])


# ------------------------------------------------------------------
# Internal helper — builds GridPlantOut from a (Plant, PlantAvailability | None) row
# ------------------------------------------------------------------
def _plant_out(plant: Plant, avail: PlantAvailability | None) -> GridPlantOut:
    return GridPlantOut(
        plant_id=plant.id,
        neso_code=plant.neso_code,
        name=plant.name,
        genco=plant.genco,
        state=plant.state,
        fuel_type=plant.fuel_type.value,
        status=plant.status.value,
        installed_capacity_mw=plant.installed_capacity_mw,
        available_capacity_mw=avail.available_capacity_mw if avail else None,
        paf_percent=avail.paf_percent if avail else None,
        as_of_date=avail.report_date if avail else None,
    )


# ------------------------------------------------------------------
# Grid status
# ------------------------------------------------------------------

@router.get("/status", response_model=GridStatusOut)
async def current_grid_status(
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Most recent national grid snapshot — total MW available, dispatched, system PAF.
    Updated daily after the NESO report scrape.
    """
    result = await db.execute(
        select(GridStatus).order_by(GridStatus.report_date.desc()).limit(1)
    )
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="No grid status data ingested yet.")
    return row


@router.get("/status/history", response_model=list[GridStatusOut])
async def grid_status_history(
    days: int = Query(90, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """Grid availability timeseries. Defaults to last 90 days (max 365)."""
    since = datetime.date.today() - datetime.timedelta(days=days)
    result = await db.execute(
        select(GridStatus)
        .where(GridStatus.report_date >= since)
        .order_by(GridStatus.report_date.asc())
    )
    return result.scalars().all()


# ------------------------------------------------------------------
# Collapses / events
# ------------------------------------------------------------------

@router.get("/collapses")
async def grid_collapses(
    start: datetime.date | None = Query(None),
    end: datetime.date | None = Query(None),
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Recorded national grid collapse events with timestamps and restoration times.
    For all event types (frequency deviations, planned outages) use `event_type` filter.
    """
    q = select(GridEvent).where(GridEvent.event_type == EventType.grid_collapse)
    if start:
        q = q.where(GridEvent.started_at >= datetime.datetime.combine(start, datetime.time.min))
    if end:
        q = q.where(GridEvent.started_at <= datetime.datetime.combine(end, datetime.time.max))
    q = q.order_by(GridEvent.started_at.desc()).limit(limit)
    result = await db.execute(q)
    return [
        {
            "id": e.id,
            "started_at": e.started_at.isoformat(),
            "restored_at": e.restored_at.isoformat() if e.restored_at else None,
            "duration_minutes": e.duration_minutes,
            "description": e.description,
        }
        for e in result.scalars().all()
    ]


@router.get("/events")
async def grid_events(
    event_type: EventType | None = Query(None),
    start: datetime.date | None = Query(None),
    end: datetime.date | None = Query(None),
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """All grid events — collapses, frequency deviations, planned outages — with optional filters."""
    q = select(GridEvent)
    if event_type:
        q = q.where(GridEvent.event_type == event_type)
    if start:
        q = q.where(GridEvent.started_at >= datetime.datetime.combine(start, datetime.time.min))
    if end:
        q = q.where(GridEvent.started_at <= datetime.datetime.combine(end, datetime.time.max))
    q = q.order_by(GridEvent.started_at.desc()).limit(limit)
    result = await db.execute(q)
    return [
        {
            "id": e.id,
            "event_type": e.event_type.value,
            "started_at": e.started_at.isoformat(),
            "restored_at": e.restored_at.isoformat() if e.restored_at else None,
            "duration_minutes": e.duration_minutes,
            "description": e.description,
            "source_report": e.source_report,
        }
        for e in result.scalars().all()
    ]


# ------------------------------------------------------------------
# Plants  (single authoritative plant catalogue — replaces /v1/plants)
# ------------------------------------------------------------------

@router.get("/plants", response_model=list[GridPlantOut])
async def grid_plants(
    fuel_type: FuelType | None = Query(None),
    state: str | None = Query(None),
    plant_status: PlantStatus | None = Query(None, alias="status"),
    neso_code: str | None = Query(None),
    limit: int = Query(100, le=500),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    All grid-connected plants with their most recent availability factor.
    Plants with no ingested availability data are included with null PAF fields.
    Filterable by fuel_type, state, status, or neso_code.
    """
    # Latest availability date per plant
    subq = (
        select(PlantAvailability.plant_id,
               func.max(PlantAvailability.report_date).label("max_date"))
        .group_by(PlantAvailability.plant_id)
        .subquery()
    )
    q = (
        select(Plant, PlantAvailability)
        .outerjoin(subq, Plant.id == subq.c.plant_id)
        .outerjoin(
            PlantAvailability,
            (PlantAvailability.plant_id == subq.c.plant_id) &
            (PlantAvailability.report_date == subq.c.max_date),
        )
    )
    if fuel_type:
        q = q.where(Plant.fuel_type == fuel_type)
    if state:
        q = q.where(Plant.state.ilike(f"%{state}%"))
    if plant_status:
        q = q.where(Plant.status == plant_status)
    if neso_code:
        q = q.where(Plant.neso_code == neso_code)

    q = q.order_by(Plant.name).limit(limit).offset(offset)
    result = await db.execute(q)
    return [_plant_out(p, a) for p, a in result.all()]


@router.get("/plants/{plant_id}", response_model=GridPlantOut)
async def grid_plant_detail(
    plant_id: int,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Individual plant stats: PAF, capacity, region, latest availability date.
    Use GET /v1/grid/plants?neso_code=XXXX to look up by NESO code.
    """
    plant_result = await db.execute(select(Plant).where(Plant.id == plant_id))
    plant = plant_result.scalar_one_or_none()
    if plant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plant not found.")

    avail_result = await db.execute(
        select(PlantAvailability)
        .where(PlantAvailability.plant_id == plant_id)
        .order_by(PlantAvailability.report_date.desc())
        .limit(1)
    )
    return _plant_out(plant, avail_result.scalar_one_or_none())
