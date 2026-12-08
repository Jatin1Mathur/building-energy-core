"""Compare renovation options end to end: demand → supply → funding → annual costs → CO2.

This is the entry point a SaaS backend calls: one building, one site, a list of options,
a price scenario and the applicant's funding situation in; a ranked comparison out.
"""

from functools import cache
from importlib import resources

import yaml
from pydantic import BaseModel, Field

from building_energy.building import Building
from building_energy.climate import MonthlyClimate
from building_energy.demand import DemandSettings, calculate_demand
from building_energy.economics import (
    Applicant,
    EconomicSettings,
    PriceScenario,
    annuity_factor,
    energy_cost_series,
    funding_amount_eur,
    funding_rates,
    load_prices,
    present_value,
    residual_value,
)
from building_energy.generators import GasBoiler, HeatGenerator, calculate_supply
from building_energy.heat_loss import design_heat_load_w
from building_energy.measures import Measure, Variant, apply_measures


class RenovationOption(BaseModel):
    name: str
    measures: list[Measure] = Field(default_factory=list)


class OptionSet(BaseModel):
    """Options for one building plus its current heat generator."""

    existing_generator: HeatGenerator
    existing_maintenance_eur_per_year: float = 0.0
    options: list[RenovationOption]


@cache
def _options_raw(name: str) -> dict:
    path = resources.files("building_energy").joinpath("data", "options", f"{name}.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_option_set(name: str = "single_family_1970") -> OptionSet:
    """Load options from YAML; ``packages: [envelope]`` expands to the package's measures."""
    raw = _options_raw(name)
    packages = raw.get("packages", {})
    options = []
    for opt in raw["options"]:
        measures = [m for p in opt.get("packages", []) for m in packages[p]]
        options.append({"name": opt["name"], "measures": measures + opt.get("measures", [])})
    return OptionSet.model_validate(
        {
            "existing_generator": raw["existing_generator"],
            "existing_maintenance_eur_per_year": raw.get("existing_maintenance_eur_per_year", 0),
            "options": options,
        }
    )


class OptionResult(BaseModel):
    name: str
    heating_need_kwh_per_m2: float
    cooling_need_kwh_per_m2: float
    heat_load_kw: float
    generator: str
    seasonal_performance: float
    final_energy_kwh: dict[str, float]
    co2_t_per_year: float
    investment_eur: float
    funding_eur: float
    capital_eur_per_year: float
    maintenance_eur_per_year: float
    energy_eur_per_year: float
    co2_price_eur_per_year: float
    bio_premium_eur_per_year: float
    total_eur_per_year: float
    first_year_energy_bill_eur: float


def evaluate_option(
    option: RenovationOption,
    building: Building,
    climate: MonthlyClimate,
    option_set: OptionSet,
    scenario: PriceScenario,
    applicant: Applicant | None = None,
    settings: EconomicSettings | None = None,
    demand_settings: DemandSettings | None = None,
) -> OptionResult:
    applicant = applicant or Applicant()
    settings = settings or EconomicSettings()
    base = Variant(building=building, generator=option_set.existing_generator)
    variant, applied = apply_measures(base, option.measures)

    demand = calculate_demand(variant.building, climate, demand_settings)
    supply = calculate_supply(demand, variant.generator, climate)

    # Funding per category (caps apply to the category total), shared out pro rata
    funding_by_measure = [0.0] * len(applied)
    for category in {m.category for m in applied if m.category}:
        idx = [i for i, m in enumerate(applied) if m.category == category]
        invest = sum(applied[i].investment_eur for i in idx)
        rates = funding_rates(category, applicant, settings.application_date)
        total = funding_amount_eur(invest, rates)
        for i in idx:
            funding_by_measure[i] = total * applied[i].investment_eur / invest if invest else 0

    a = annuity_factor(settings.interest_rate, settings.period_years)
    q_t = (1 + settings.interest_rate) ** settings.period_years
    capital = sum(
        (
            (m.investment_eur - f)
            - residual_value(m.investment_eur - f, m.lifetime_years, settings.period_years) / q_t
        )
        * a
        for m, f in zip(applied, funding_by_measure, strict=True)
    )

    replaced_heating = any(m.category == "heating" or "boiler" in m.label.lower() for m in applied)
    base_maintenance = sum(m.maintenance_eur_per_year for m in applied)
    if not replaced_heating:
        base_maintenance += option_set.existing_maintenance_eur_per_year
    maintenance_series = [
        base_maintenance * (1 + scenario.maintenance_price_change) ** t
        for t in range(settings.period_years)
    ]

    new_gas = isinstance(variant.generator, GasBoiler) and variant.generator.new_installation
    series = energy_cost_series(supply.final_energy_kwh, scenario, settings, new_gas)

    def annual(values: list[float]) -> float:
        return present_value(values, settings.interest_rate) * a

    energy = annual(series["energy"])
    co2_cost = annual(series["co2"])
    bio = annual(series["bio_premium"])
    maintenance = annual(maintenance_series)

    factors = load_prices().emission_factors_kg_per_kwh
    co2_t = sum(kwh * factors[carrier] for carrier, kwh in supply.final_energy_kwh.items()) / 1000

    return OptionResult(
        name=option.name,
        heating_need_kwh_per_m2=demand.heating_need_kwh_per_m2,
        cooling_need_kwh_per_m2=demand.cooling_need_kwh_per_m2,
        heat_load_kw=design_heat_load_w(variant.building, climate.design_temperature_c) / 1000,
        generator=supply.generator,
        seasonal_performance=supply.seasonal_performance,
        final_energy_kwh=supply.final_energy_kwh,
        co2_t_per_year=co2_t,
        investment_eur=sum(m.investment_eur for m in applied),
        funding_eur=sum(funding_by_measure),
        capital_eur_per_year=capital,
        maintenance_eur_per_year=maintenance,
        energy_eur_per_year=energy,
        co2_price_eur_per_year=co2_cost,
        bio_premium_eur_per_year=bio,
        total_eur_per_year=capital + maintenance + energy + co2_cost + bio,
        first_year_energy_bill_eur=series["energy"][0]
        + series["co2"][0]
        + series["bio_premium"][0],
    )


def compare_options(
    building: Building,
    climate: MonthlyClimate,
    option_set: OptionSet,
    scenario: PriceScenario,
    applicant: Applicant | None = None,
    settings: EconomicSettings | None = None,
) -> list[OptionResult]:
    """Evaluate all options; results keep the input order."""
    return [
        evaluate_option(opt, building, climate, option_set, scenario, applicant, settings)
        for opt in option_set.options
    ]
