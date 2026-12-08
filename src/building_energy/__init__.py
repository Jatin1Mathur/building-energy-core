"""Calculation core for building energy demand and renovation planning."""

__version__ = "1.0.0"

from building_energy.building import (
    Building,
    Element,
    ElementType,
    available_buildings,
    load_building,
)
from building_energy.climate import MonthlyClimate, available_climates, load_climate
from building_energy.demand import DemandResult, DemandSettings, calculate_demand
from building_energy.heat_loss import (
    HeatLossResult,
    calculate_heat_loss,
    design_heat_load_w,
    transmission_coefficient_w_per_k,
    ventilation_coefficient_w_per_k,
)

__all__ = [
    "__version__",
    "Building",
    "DemandResult",
    "DemandSettings",
    "Element",
    "ElementType",
    "HeatLossResult",
    "MonthlyClimate",
    "available_buildings",
    "available_climates",
    "calculate_demand",
    "calculate_heat_loss",
    "design_heat_load_w",
    "load_building",
    "load_climate",
    "transmission_coefficient_w_per_k",
    "ventilation_coefficient_w_per_k",
]
