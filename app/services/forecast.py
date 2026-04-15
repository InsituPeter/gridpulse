"""
Supply hours forecast — statistical baseline model.
Computes a 7-day forward prediction by:
  1. Taking the trailing 30-day average supply hours for the state.
  2. Applying day-of-week seasonality weights (weekends tend to be slightly better
     due to reduced industrial demand).
  3. Adding ±confidence interval based on historical standard deviation.

Replace _predict() with an ML model (e.g. sklearn / statsforecast) when
sufficient historical data exists (recommend ≥6 months per state).
"""

import datetime
import math
import statistics

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.zone import ZoneUptime

# Day-of-week multipliers (0=Mon … 6=Sun)
_DOW_WEIGHTS = {0: 0.97, 1: 0.97, 2: 0.98, 3: 0.98, 4: 1.00, 5: 1.03, 6: 1.05}


async def forecast_supply_hours(
    state: str, db: AsyncSession, horizon_days: int = 7
) -> list[dict]:
    since = datetime.date.today() - datetime.timedelta(days=30)
    result = await db.execute(
        select(ZoneUptime.supply_hours)
        .where(ZoneUptime.state == state, ZoneUptime.report_date >= since)
        .order_by(ZoneUptime.report_date.asc())
    )
    historical = [r[0] for r in result.all()]

    if not historical:
        return []

    mean = statistics.mean(historical)
    std = statistics.stdev(historical) if len(historical) > 1 else 1.0
    confidence = max(0.0, 1.0 - (std / max(mean, 0.1)))  # higher std → lower confidence

    forecasts = []
    for i in range(1, horizon_days + 1):
        target_date = datetime.date.today() + datetime.timedelta(days=i)
        dow = target_date.weekday()
        predicted = min(24.0, max(0.0, mean * _DOW_WEIGHTS[dow]))
        forecasts.append({
            "date": target_date,
            "predicted_supply_hours": round(predicted, 2),
            "confidence": round(confidence, 2),
        })
    return forecasts
