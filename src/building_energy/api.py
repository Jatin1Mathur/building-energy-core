"""REST API around the calculation core (step 6).

The core stays a plain Python library; this thin FastAPI layer only validates requests and
serialises results, which is how a calculation core is typically embedded in a SaaS backend.

Run:  uvicorn building_energy.api:app --reload    then open http://127.0.0.1:8000/docs
"""

from datetime import date
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from building_energy import __version__
from building_energy.building import Building, available_buildings, load_building
from building_energy.climate import MonthlyClimate, available_climates, load_climate
from building_energy.demand import DemandSettings, MonthResult, calculate_demand
from building_energy.economics import (
    Applicant,
    EconomicSettings,
    FundingRates,
    funding_rates,
    load_prices,
)
from building_energy.heat_loss import HeatLossResult, calculate_heat_loss
from building_energy.options import OptionResult, OptionSet, compare_options, load_option_set

app = FastAPI(
    title="Building Energy Core",
    version=__version__,
    description="Heating/cooling demand, heat generators and renovation economics for buildings.",
)


# --- request / response schemas ---------------------------------------------------------------


class BuildingRequest(BaseModel):
    building: Building | None = Field(default=None, description="Inline building definition")
    example: str | None = Field(default=None, description="Or the name of a bundled example")
    climate: str = "freiburg"

    def resolve(self) -> tuple[Building, MonthlyClimate]:
        try:
            climate = load_climate(self.climate)
            if self.building is not None:
                return self.building, climate
            return load_building(self.example or "single_family_1970"), climate
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


class DemandRequest(BuildingRequest):
    settings: DemandSettings = Field(default_factory=DemandSettings)


class DemandResponse(BaseModel):
    building: str
    climate: str
    floor_area_m2: float
    heating_need_kwh: float
    cooling_need_kwh: float
    heating_need_kwh_per_m2: float
    cooling_need_kwh_per_m2: float
    months: list[MonthResult]


class CompareRequest(BuildingRequest):
    option_set: OptionSet | None = Field(default=None, description="Inline options")
    option_example: str = "single_family_1970"
    scenario: Literal["low", "medium", "high"] = "medium"
    applicant: Applicant = Field(default_factory=Applicant)
    economics: EconomicSettings = Field(default_factory=EconomicSettings)


class CompareResponse(BaseModel):
    scenario: str
    cheapest_option: str
    lowest_co2_option: str
    results: list[OptionResult]


# --- endpoints --------------------------------------------------------------------------------


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/v1/catalog")
def catalog() -> dict:
    prices = load_prices()
    return {
        "climates": available_climates(),
        "buildings": available_buildings(),
        "price_scenarios": {k: v.description for k, v in prices.scenarios.items()},
        "price_data_version": prices.version,
    }


@app.post("/v1/heat-loss", response_model=HeatLossResult)
def heat_loss(request: BuildingRequest) -> HeatLossResult:
    building, _ = request.resolve()
    return calculate_heat_loss(building)


@app.post("/v1/demand", response_model=DemandResponse)
def demand(request: DemandRequest) -> DemandResponse:
    building, climate = request.resolve()
    result = calculate_demand(building, climate, request.settings)
    return DemandResponse(
        building=result.building,
        climate=result.climate,
        floor_area_m2=result.floor_area_m2,
        months=result.months,
        **result.summary(),
    )


@app.get("/v1/funding/{category}", response_model=FundingRates)
def funding(
    category: Literal["heating", "envelope"],
    on: date | None = None,
    taxable_income_eur: float | None = None,
    has_isfp: bool = False,
) -> FundingRates:
    applicant = Applicant(taxable_income_eur=taxable_income_eur, has_isfp=has_isfp)
    try:
        return funding_rates(category, applicant, on or date.today())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/v1/options/compare", response_model=CompareResponse)
def compare(request: CompareRequest) -> CompareResponse:
    building, climate = request.resolve()
    try:
        option_set = request.option_set or load_option_set(request.option_example)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="unknown option set") from exc
    scenario = load_prices().scenarios[request.scenario]
    results = compare_options(
        building, climate, option_set, scenario, request.applicant, request.economics
    )
    return CompareResponse(
        scenario=request.scenario,
        cheapest_option=min(results, key=lambda r: r.total_eur_per_year).name,
        lowest_co2_option=min(results, key=lambda r: r.co2_t_per_year).name,
        results=results,
    )
