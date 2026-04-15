from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import datetime

from app.auth.api_keys import get_current_key
from app.database import get_db
from app.models.api_key import ApiKey
from app.models.tariff import TariffRate
from app.models.zone import ZoneUptime, ServiceBand
from app.schemas.business import (
    AuditIn, AuditOut,
    ForecastOut, ForecastDayOut,
    SimulationIn, SimulationOut,
    TariffOut, SavingsOut,
)
from app.services.constants import STATE_DISCO, BAND_HOURS, hours_to_band
from app.services.forecast import forecast_supply_hours
from app.services.simulation import run_simulation

router = APIRouter(prefix="/business", tags=["Business"])


async def _get_tariff(state: str, db: AsyncSession) -> TariffRate | None:
    disco = STATE_DISCO.get(state.title())
    if not disco:
        return None
    zone = await db.execute(
        select(ZoneUptime)
        .where(ZoneUptime.state == state.title())
        .order_by(ZoneUptime.report_date.desc())
        .limit(1)
    )
    zone_row = zone.scalar_one_or_none()
    band = zone_row.service_band if zone_row else ServiceBand.D

    result = await db.execute(
        select(TariffRate)
        .where(TariffRate.disco == disco, TariffRate.band == band,
               TariffRate.effective_from <= datetime.date.today())
        .order_by(TariffRate.effective_from.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


@router.post("/audit", response_model=AuditOut)
async def business_audit(
    body: AuditIn,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Submit a business energy profile and receive a grid dependency score (0–100)
    with risk level and actionable recommendations.
    """
    downtime_daily = max(0.0, 24.0 - body.avg_grid_hours_per_day)
    downtime_monthly = downtime_daily * 30
    dependency = min(100.0, (downtime_daily / 24.0) * 100)

    risk = (
        "low" if dependency < 25 else
        "medium" if dependency < 50 else
        "high" if dependency < 75 else
        "critical"
    )

    recommendations: list[str] = []
    if not body.has_solar and dependency > 40:
        recommendations.append("Install solar + battery to eliminate daytime outage exposure.")
    if not body.has_generator and body.critical_load_kw > 0:
        recommendations.append(
            f"Your critical load ({body.critical_load_kw} kW) has no backup — "
            "a generator is strongly advised."
        )
    if dependency > 60:
        recommendations.append(
            "Consider applying for tariff reclassification: document supply hours "
            "per NERC Order FRC/DO/2024/001 using /v1/zone/{state}/history."
        )
    if not recommendations:
        recommendations.append("Energy profile looks resilient. Monitor via /v1/zone/{state}.")

    return AuditOut(
        state=body.state,
        grid_dependency_score=round(dependency, 1),
        avg_grid_hours_per_day=body.avg_grid_hours_per_day,
        estimated_downtime_hours_monthly=round(downtime_monthly, 1),
        risk_level=risk,
        recommendations=recommendations,
    )


@router.get("/forecast/{state}", response_model=ForecastOut)
async def supply_forecast(
    state: str,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Predicted supply hours for the next 7 days based on trailing 30-day historical average.
    Confidence score reflects historical volatility (1.0 = perfectly stable, 0.0 = unpredictable).
    """
    days = await forecast_supply_hours(state.title(), db)
    if not days:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Insufficient historical data for '{state}' to generate a forecast."
        )
    return ForecastOut(
        state=state.title(),
        generated_at=datetime.datetime.utcnow(),
        forecast=[ForecastDayOut(**d) for d in days],
    )


@router.post("/simulate", response_model=SimulationOut)
async def simulate_energy_mix(
    body: SimulationIn,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Model the monthly cost of grid-only, generator-supplemented, and solar+battery scenarios
    for a given state and usage profile.
    """
    tariff = await _get_tariff(body.state, db)
    if tariff is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No tariff data found for '{body.state}'. Seed tariff rates first."
        )
    return run_simulation(body, tariff.rate_naira_per_kwh, tariff.band.value)


@router.get("/tariff/{state}", response_model=TariffOut)
async def state_tariff(
    state: str,
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """Current applicable tariff band and rate (₦/kWh) for a Nigerian state."""
    disco = STATE_DISCO.get(state.title())
    if not disco:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail=f"Unknown state: '{state}'.")
    tariff = await _get_tariff(state, db)
    if tariff is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="No tariff data for this state yet.")
    return TariffOut(
        state=state.title(),
        disco=disco.value,
        service_band=tariff.band.value,
        rate_naira_per_kwh=tariff.rate_naira_per_kwh,
        effective_from=tariff.effective_from,
    )


@router.get("/savings/{state}", response_model=SavingsOut)
async def savings_estimate(
    state: str,
    monthly_kwh: float = 500.0,
    solar_install_cost_naira: float = 4_500_000.0,  # ₦4.5M typical residential install
    db: AsyncSession = Depends(get_db),
    _key: ApiKey = Depends(get_current_key),
):
    """
    Estimated monthly generator cost vs solar amortised cost, and solar payback period.
    Default params represent a typical Nigerian SME (500 kWh/month, ₦4.5M solar install).
    """
    tariff = await _get_tariff(state, db)
    if tariff is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                            detail="No tariff data for this state yet.")

    diesel_price = 1_200.0        # ₦/litre — update via config in future
    litres_per_kwh = 0.35
    maintenance_monthly = 15_000.0

    gen_monthly = (monthly_kwh * litres_per_kwh * diesel_price) + maintenance_monthly

    solar_lifespan = 25.0
    solar_monthly = (solar_install_cost_naira / solar_lifespan / 12) + (monthly_kwh * 0.15 * tariff.rate_naira_per_kwh)

    annual_savings = (gen_monthly - solar_monthly) * 12
    payback = solar_install_cost_naira / max((gen_monthly - solar_monthly) * 12, 1)

    return SavingsOut(
        state=state.title(),
        service_band=tariff.band.value,
        monthly_generator_cost_naira=round(gen_monthly, 2),
        monthly_solar_cost_naira=round(solar_monthly, 2),
        annual_savings_naira=round(annual_savings, 2),
        solar_payback_years=round(payback, 1),
    )
