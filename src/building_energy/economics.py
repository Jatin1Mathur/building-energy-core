"""Economic evaluation: VDI 2067 annuity method, BEG funding, price scenarios, GModG (step 5).

VDI 2067-1 compares options with different investment and running costs by converting
everything into one constant annual amount (the annuity) over an observation period T:

    a = (q − 1) / (1 − q^−T)                       annuity factor, q = 1 + interest rate
    b = (1 − (r/q)^T) / (q − r)                    price-dynamic cash-value factor (price change r)
    A_N,K = (I − R_W / q^T) · a                    capital costs, R_W = residual value at T
    A_N,V = A_V1 · a · b                           demand-related costs (energy) with price change

Because the CO2 price does not change at a constant rate, energy costs are discounted
year by year instead (present value · a). For constant rates this equals A_V1 · a · b, which
the tests check.
"""

from datetime import date
from functools import cache
from importlib import resources
from typing import Literal

import yaml
from pydantic import BaseModel, Field

# --------------------------------------------------------------------------------------------
# Financial maths
# --------------------------------------------------------------------------------------------


def annuity_factor(interest_rate: float, years: int) -> float:
    """a = (q − 1) / (1 − q^−T); for zero interest a = 1/T."""
    if interest_rate == 0:
        return 1 / years
    q = 1 + interest_rate
    return (q - 1) / (1 - q**-years)


def price_dynamic_factor(price_change: float, interest_rate: float, years: int) -> float:
    """VDI 2067 cash-value factor b for a price rising by ``price_change`` per year."""
    q, r = 1 + interest_rate, 1 + price_change
    if abs(r - q) < 1e-12:
        return years / q
    return (1 - (r / q) ** years) / (q - r)


def present_value(cash_flows: list[float], interest_rate: float) -> float:
    """Present value of payments at the end of years 1..T."""
    q = 1 + interest_rate
    return sum(c / q**t for t, c in enumerate(cash_flows, start=1))


def residual_value(investment: float, lifetime_years: int, period_years: int) -> float:
    """Linear residual value at the end of the observation period (zero if worn out)."""
    remaining = max(lifetime_years - period_years, 0)
    return investment * remaining / lifetime_years


# --------------------------------------------------------------------------------------------
# Data files
# --------------------------------------------------------------------------------------------


def _read_yaml(*parts: str) -> dict:
    path = resources.files("building_energy").joinpath("data", *parts)
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class PriceScenario(BaseModel):
    name: str
    description: str
    gas_eur_per_kwh: float = Field(gt=0)
    electricity_eur_per_kwh: float = Field(gt=0)
    gas_price_change: float
    electricity_price_change: float
    maintenance_price_change: float
    co2_eur_per_t: dict[int, float]

    def co2_price(self, year: int) -> float:
        """CO2 price for a year, linear between the given points, constant outside them."""
        points = sorted(self.co2_eur_per_t.items())
        if year <= points[0][0]:
            return points[0][1]
        for (y0, p0), (y1, p1) in zip(points, points[1:], strict=False):
            if y0 <= year <= y1:
                return p0 + (p1 - p0) * (year - y0) / (y1 - y0)
        return points[-1][1]


class PriceData(BaseModel):
    version: str
    vat: float
    co2_factor_gas_kg_per_kwh: float
    emission_factors_kg_per_kwh: dict[str, float]
    biomethane_premium_eur_per_kwh: float
    scenarios: dict[str, PriceScenario]


@cache
def load_prices() -> PriceData:
    raw = _read_yaml("economics", "prices.yaml")
    raw["scenarios"] = {k: {"name": k, **v} for k, v in raw["scenarios"].items()}
    return PriceData.model_validate(raw)


@cache
def load_bio_quota() -> list[tuple[int, float]]:
    raw = _read_yaml("economics", "legal_gmodg.yaml")
    return sorted((e["from_year"], e["share"]) for e in raw["bio_fuel_quota_new_fossil_heating"])


def bio_fuel_share(year: int) -> float:
    """Minimum bio-fuel share for a gas heating installed under the GModG."""
    share = 0.0
    for from_year, s in load_bio_quota():
        if year >= from_year:
            share = s
    return share


# --------------------------------------------------------------------------------------------
# Funding (BEG EM)
# --------------------------------------------------------------------------------------------


class Applicant(BaseModel):
    """Who applies for funding; decides which bonuses apply."""

    owner_occupied: bool = True
    replaces_working_fossil_heating: bool = True  # condition for the climate speed bonus
    taxable_income_eur: float | None = None  # None = no income bonus
    has_minor_child: bool = False
    has_isfp: bool = False  # individual renovation roadmap (individueller Sanierungsfahrplan)
    eu_made_heat_pump: bool = True


class FundingRates(BaseModel):
    category: Literal["heating", "envelope"]
    rate: float
    eligible_cost_cap_eur: float
    breakdown: dict[str, float]


@cache
def _funding_data() -> dict:
    return _read_yaml("economics", "funding_beg.yaml")


def heating_schedule_entry(on: date) -> dict:
    """Merge all heating schedule entries valid on a date (later entries override earlier)."""
    merged: dict = {}
    for entry in _funding_data()["heating"]["schedule"]:
        valid_from = entry["valid_from"]
        if valid_from <= on:
            merged.update({k: v for k, v in entry.items() if k != "valid_from"})
    if not merged:
        raise ValueError(f"no BEG heating rules known for {on}")
    return merged


def funding_rates(category: str, applicant: Applicant, on: date) -> FundingRates:
    data = _funding_data()
    if category == "envelope":
        env = data["envelope"]
        bonus = env["isfp_bonus"] if applicant.has_isfp else 0.0
        cap = (
            env["eligible_costs_first_unit_with_isfp_eur"]
            if applicant.has_isfp
            else env["eligible_costs_first_unit_eur"]
        )
        return FundingRates(
            category="envelope",
            rate=env["base_rate"] + bonus,
            eligible_cost_cap_eur=cap,
            breakdown={"base": env["base_rate"], "isfp": bonus},
        )
    if category != "heating":
        raise ValueError(f"unknown funding category '{category}'")

    rules = data["heating"]
    entry = heating_schedule_entry(on)
    parts = {"base": entry["base_rate"]}
    if applicant.eu_made_heat_pump:
        parts["eu_value_added"] = entry["eu_value_added_bonus"]
    if applicant.owner_occupied and applicant.replaces_working_fossil_heating:
        parts["climate_speed"] = entry["climate_speed_bonus"]
    shift = rules["child_threshold_shift_eur"] if applicant.has_minor_child else 0
    max_rate = rules["max_rate"]
    if applicant.owner_occupied and applicant.taxable_income_eur is not None:
        for step in rules["income_bonus"]:
            if applicant.taxable_income_eur <= step["up_to_eur"] + shift:
                parts["income"] = step["rate"]
                break
        if applicant.taxable_income_eur <= rules["low_income_limit_eur"] + shift:
            max_rate = rules["max_rate_low_income"]
    return FundingRates(
        category="heating",
        rate=min(sum(parts.values()), max_rate),
        eligible_cost_cap_eur=entry["eligible_costs_first_unit_eur"],
        breakdown=parts,
    )


def funding_amount_eur(investment_eur: float, rates: FundingRates) -> float:
    return min(investment_eur, rates.eligible_cost_cap_eur) * rates.rate


# --------------------------------------------------------------------------------------------
# Annual costs of one option
# --------------------------------------------------------------------------------------------


class EconomicSettings(BaseModel):
    start_year: int = 2027
    period_years: int = Field(default=20, ge=1, le=50)
    interest_rate: float = Field(default=0.03, ge=0, le=0.15)
    application_date: date = date(2026, 12, 15)


class CostResult(BaseModel):
    investment_eur: float
    funding_eur: float
    capital_eur_per_year: float
    maintenance_eur_per_year: float
    energy_eur_per_year: float
    co2_eur_per_year: float
    bio_premium_eur_per_year: float
    total_eur_per_year: float
    first_year_energy_bill_eur: float


def energy_cost_series(
    final_energy_kwh: dict[str, float],
    scenario: PriceScenario,
    settings: EconomicSettings,
    new_gas_heating: bool,
) -> dict[str, list[float]]:
    """Yearly energy, CO2 and bio-fuel premium costs over the observation period."""
    prices = load_prices()
    gas = final_energy_kwh.get("gas", 0.0)
    electricity = final_energy_kwh.get("electricity", 0.0)
    series: dict[str, list[float]] = {"energy": [], "co2": [], "bio_premium": []}
    for t in range(settings.period_years):
        year = settings.start_year + t
        bio = bio_fuel_share(year) if (new_gas_heating and gas > 0) else 0.0
        gas_price = scenario.gas_eur_per_kwh * (1 + scenario.gas_price_change) ** t
        el_price = scenario.electricity_eur_per_kwh * (1 + scenario.electricity_price_change) ** t
        co2_per_kwh = (
            scenario.co2_price(year) * prices.co2_factor_gas_kg_per_kwh / 1000 * (1 + prices.vat)
        )
        series["energy"].append(gas * gas_price + electricity * el_price)
        series["co2"].append(gas * (1 - bio) * co2_per_kwh)  # biomethane carries no CO2 price
        series["bio_premium"].append(gas * bio * prices.biomethane_premium_eur_per_kwh)
    return series
