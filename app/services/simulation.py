"""
Energy cost simulation — compares grid-only, generator, and solar scenarios.

All costs in Nigerian Naira (₦). Inputs come from the /v1/business/simulate endpoint.
"""

from app.schemas.business import SimulationIn, SimulationOut, ScenarioCostOut


def run_simulation(inp: SimulationIn, rate_naira_per_kwh: float, band: str) -> SimulationOut:
    monthly_kwh = inp.monthly_kwh
    scenarios: list[ScenarioCostOut] = []

    # --- Scenario 1: Grid only ---
    grid_monthly = monthly_kwh * rate_naira_per_kwh
    scenarios.append(ScenarioCostOut(
        label="grid_only",
        monthly_cost_naira=round(grid_monthly, 2),
        annual_cost_naira=round(grid_monthly * 12, 2),
        notes=f"Assumes all {monthly_kwh} kWh from grid at ₦{rate_naira_per_kwh}/kWh (Band {band}).",
    ))

    # --- Scenario 2: Generator supplement ---
    if inp.generator_kva:
        # Assume generator covers outage hours; grid covers supply hours
        # Grid share: clamp at fraction of month with power available (use 40% as default if unknown)
        grid_fraction = 0.40
        gen_fraction = 1 - grid_fraction
        grid_cost = monthly_kwh * grid_fraction * rate_naira_per_kwh
        gen_kwh = monthly_kwh * gen_fraction
        diesel_cost = (gen_kwh * inp.generator_efficiency_litres_per_kwh
                       * inp.diesel_price_naira_per_litre)
        maintenance = 15_000  # ₦ flat monthly estimate
        gen_monthly = grid_cost + diesel_cost + maintenance
        scenarios.append(ScenarioCostOut(
            label="generator_supplement",
            monthly_cost_naira=round(gen_monthly, 2),
            annual_cost_naira=round(gen_monthly * 12, 2),
            notes=(
                f"Grid covers ~{int(grid_fraction*100)}% of load; generator covers the rest. "
                f"Diesel at ₦{inp.diesel_price_naira_per_litre}/L, "
                f"{inp.generator_efficiency_litres_per_kwh} L/kWh. "
                f"₦15,000/month maintenance included."
            ),
        ))

    # --- Scenario 3: Solar + battery ---
    if inp.solar_install_cost_naira and inp.solar_capacity_kwp:
        # Amortise capex over lifespan; assume ₦0 fuel cost
        annual_capex = inp.solar_install_cost_naira / inp.solar_lifespan_years
        monthly_capex = annual_capex / 12
        # Solar covers daytime load; small grid top-up for nights
        grid_topup = monthly_kwh * 0.15 * rate_naira_per_kwh
        solar_monthly = monthly_capex + grid_topup
        scenarios.append(ScenarioCostOut(
            label="solar_plus_battery",
            monthly_cost_naira=round(solar_monthly, 2),
            annual_cost_naira=round(solar_monthly * 12, 2),
            notes=(
                f"₦{inp.solar_install_cost_naira:,.0f} capex amortised over "
                f"{inp.solar_lifespan_years:.0f} yrs. "
                f"15% of load remains on grid (nights/overcast)."
            ),
        ))

    recommended = min(scenarios, key=lambda s: s.monthly_cost_naira).label

    return SimulationOut(
        state=inp.state,
        tariff_band=band,
        rate_naira_per_kwh=rate_naira_per_kwh,
        scenarios=scenarios,
        recommended=recommended,
    )
