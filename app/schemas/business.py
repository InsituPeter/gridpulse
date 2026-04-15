from pydantic import BaseModel, Field
import datetime


# --- Audit ---

class AuditIn(BaseModel):
    state: str
    monthly_kwh: float = Field(..., gt=0, description="Average monthly electricity consumption in kWh")
    avg_grid_hours_per_day: float = Field(..., ge=0, le=24)
    has_generator: bool = False
    has_solar: bool = False
    critical_load_kw: float = Field(0, ge=0, description="Load that cannot tolerate outages (kW)")


class AuditOut(BaseModel):
    state: str
    grid_dependency_score: float           # 0–100; higher = more dependent on unreliable grid
    avg_grid_hours_per_day: float
    estimated_downtime_hours_monthly: float
    risk_level: str                        # "low" | "medium" | "high" | "critical"
    recommendations: list[str]


# --- Forecast ---

class ForecastDayOut(BaseModel):
    date: datetime.date
    predicted_supply_hours: float
    confidence: float                      # 0.0–1.0


class ForecastOut(BaseModel):
    state: str
    generated_at: datetime.datetime
    forecast: list[ForecastDayOut]


# --- Simulation ---

class SimulationIn(BaseModel):
    state: str
    monthly_kwh: float = Field(..., gt=0)
    tariff_band: str | None = None         # inferred from state if omitted

    # Generator params
    generator_kva: float | None = None
    diesel_price_naira_per_litre: float = Field(1200.0, gt=0)
    generator_efficiency_litres_per_kwh: float = Field(0.35, gt=0)

    # Solar params
    solar_capacity_kwp: float | None = None
    battery_capacity_kwh: float | None = None
    solar_install_cost_naira: float | None = None
    solar_lifespan_years: float = Field(25.0, gt=0)


class ScenarioCostOut(BaseModel):
    label: str
    monthly_cost_naira: float
    annual_cost_naira: float
    notes: str


class SimulationOut(BaseModel):
    state: str
    tariff_band: str
    rate_naira_per_kwh: float
    scenarios: list[ScenarioCostOut]
    recommended: str                       # label of the cheapest viable scenario


# --- Tariff ---

class TariffOut(BaseModel):
    state: str
    disco: str
    service_band: str
    rate_naira_per_kwh: float
    effective_from: datetime.date


# --- Savings ---

class SavingsOut(BaseModel):
    state: str
    service_band: str
    monthly_generator_cost_naira: float
    monthly_solar_cost_naira: float
    annual_savings_naira: float
    solar_payback_years: float
