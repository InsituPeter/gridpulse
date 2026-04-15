from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import datetime

from app.auth.api_keys import get_current_key
from app.database import get_db
from app.models.api_key import ApiKey
from app.models.zone import ZoneUptime, ZoneReport, DisCo
from app.models.subscription import EventType
from app.schemas.zone import (
    ZoneStatusOut, ZoneBandOut, ZoneHistoryOut,
    OutageReportIn, OutageReportOut, OutageFeedOut,
)
from app.services.constants import STATE_DISCO, BAND_HOURS, hours_to_band
from app.services.webhooks import dispatch_event

router = APIRouter(prefix="/zone", tags=["Zone"])


async def _get_latest_zone(state: str, db: AsyncSession) -> ZoneUptime:
    result = await db.execute(
        select(ZoneUptime)
        .where(ZoneUptime.state == state)
        .order_by(ZoneUptime.report_date.desc())
        .limit(1)
    )
    row = result.scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No uptime data for state '{state}'. Check spelling or try a crowd report."
        )
    return row


@router.get("/outages", response_model=list[OutageFeedOut])
async def outage_feed(
    state: str | None = Query(None),
    disco: DisCo | None = Query(None),
    since: datetime.date | None = Query(None),
    limit: int = Query(100, le=500),
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Aggregated outage feed from crowd-sourced reports, filterable by state, DisCo, and date.
    """
    q = select(ZoneReport).order_by(ZoneReport.outage_started_at.desc())
    if state:
        q = q.where(ZoneReport.state.ilike(f"%{state}%"))
    if since:
        q = q.where(ZoneReport.outage_started_at >= datetime.datetime.combine(since, datetime.time.min))
    q = q.limit(limit)
    result = await db.execute(q)
    rows = result.scalars().all()
    return [
        OutageFeedOut(
            id=r.id,
            state=r.state,
            lga=r.lga,
            outage_started_at=r.outage_started_at,
            duration_hours=r.duration_hours,
            verified=r.verified,
        )
        for r in rows
    ]


@router.post("/report", response_model=OutageReportOut, status_code=status.HTTP_201_CREATED)
async def report_outage(
    body: OutageReportIn,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Crowd-report a power outage. Reports are aggregated to build zone uptime history
    and trigger webhook events for subscribers.
    """
    report = ZoneReport(
        state=body.state,
        lga=body.lga,
        latitude=body.latitude,
        longitude=body.longitude,
        outage_started_at=body.outage_started_at,
        duration_hours=body.duration_hours,
        reporter_note=body.note,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)

    background.add_task(
        dispatch_event,
        EventType.zone_outage_started,
        {"state": body.state, "started_at": body.outage_started_at.isoformat()},
        state_filter=body.state,
    )

    return OutageReportOut(
        id=report.id,
        state=report.state,
        outage_started_at=report.outage_started_at,
        submitted_at=report.submitted_at,
        message="Report received. Thank you for contributing to grid transparency.",
    )


@router.get("/{state}", response_model=ZoneStatusOut)
async def zone_status(
    state: str,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """Current supply hours/day and DisCo for a Nigerian state."""
    row = await _get_latest_zone(state.title(), db)
    return ZoneStatusOut(
        state=row.state,
        disco=row.disco.value,
        supply_hours_today=row.supply_hours,
        service_band=row.service_band.value,
        as_of_date=row.report_date,
    )


@router.get("/{state}/band", response_model=ZoneBandOut)
async def zone_band(
    state: str,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """Current NERC service band (A–E) for a state and the minimum supply hours it implies."""
    row = await _get_latest_zone(state.title(), db)
    return ZoneBandOut(
        state=row.state,
        disco=row.disco.value,
        service_band=row.service_band.value,
        min_hours_per_day=BAND_HOURS[row.service_band],
        as_of_date=row.report_date,
    )


@router.get("/{state}/history", response_model=list[ZoneHistoryOut])
async def zone_history(
    state: str,
    days: int = Query(30, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """30-day (default) uptime log for a state."""
    since = datetime.date.today() - datetime.timedelta(days=days)
    result = await db.execute(
        select(ZoneUptime)
        .where(ZoneUptime.state == state.title(), ZoneUptime.report_date >= since)
        .order_by(ZoneUptime.report_date.asc())
    )
    rows = result.scalars().all()
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=f"No history for '{state}'.")
    return [
        ZoneHistoryOut(
            state=r.state,
            date=r.report_date,
            supply_hours=r.supply_hours,
            service_band=r.service_band.value,
        )
        for r in rows
    ]
