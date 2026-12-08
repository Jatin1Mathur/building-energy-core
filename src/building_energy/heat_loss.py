"""Heat loss coefficients of a building (step 1 of the calculation core).

A building loses heat in two ways:

* Transmission: heat conducted through walls, roof, floor and windows.
  H_T = Σ (b_i · U_i · A_i) + ΔU_WB · A
* Ventilation: warm air replaced by cold outside air.
  H_V = ρ·c_p · n · V

Both are in W/K: watts lost per kelvin of indoor/outdoor temperature difference.
Multiplying by a temperature difference gives a power (W); multiplying by
kelvin-hours over a month gives energy (Wh). Every later step builds on these two numbers.
"""

from pydantic import BaseModel

from building_energy.building import Building

# Volumetric heat capacity of air ρ·c_p in Wh/(m³·K):
# 1.2 kg/m³ · 1005 J/(kg·K) = 1206 J/(m³·K) = 0.335 Wh/(m³·K), rounded to 0.34 as in the standards.
AIR_HEAT_CAPACITY_WH_PER_M3K = 0.34


def transmission_coefficient_w_per_k(building: Building) -> float:
    """Transmission heat transfer coefficient H_T in W/K, including thermal bridges."""
    elements = sum(e.temperature_factor * e.u_value * e.area_m2 for e in building.elements)
    thermal_bridges = building.thermal_bridge_surcharge * building.envelope_area_m2
    return elements + thermal_bridges


def ventilation_coefficient_w_per_k(building: Building) -> float:
    """Ventilation heat transfer coefficient H_V in W/K."""
    return (
        AIR_HEAT_CAPACITY_WH_PER_M3K * building.air_change_rate_per_h * building.net_air_volume_m3
    )


def design_heat_load_w(building: Building, outdoor_design_temperature_c: float) -> float:
    """Simplified heat load in W on the coldest design day: (H_T + H_V) · (θ_i − θ_e).

    This is the rough version used for early planning. A full heating-load calculation
    (DIN EN 12831) adds reheating and per-room details; it is not needed for annual demand.
    """
    delta_t = building.indoor_temperature_c - outdoor_design_temperature_c
    if delta_t <= 0:
        raise ValueError("outdoor design temperature must be below indoor temperature")
    h_total = transmission_coefficient_w_per_k(building) + ventilation_coefficient_w_per_k(building)
    return h_total * delta_t


class HeatLossResult(BaseModel):
    """Summary of step 1 for one building."""

    transmission_w_per_k: float
    ventilation_w_per_k: float
    total_w_per_k: float
    specific_transmission_w_per_m2k: float  # H'_T = H_T / A, a standard quality indicator
    transmission_by_element_w_per_k: dict[str, float]


def calculate_heat_loss(building: Building) -> HeatLossResult:
    """Run all step-1 calculations and return them as one result object."""
    h_t = transmission_coefficient_w_per_k(building)
    h_v = ventilation_coefficient_w_per_k(building)
    by_element = {e.name: e.temperature_factor * e.u_value * e.area_m2 for e in building.elements}
    by_element["thermal bridges"] = building.thermal_bridge_surcharge * building.envelope_area_m2
    return HeatLossResult(
        transmission_w_per_k=h_t,
        ventilation_w_per_k=h_v,
        total_w_per_k=h_t + h_v,
        specific_transmission_w_per_m2k=h_t / building.envelope_area_m2,
        transmission_by_element_w_per_k=by_element,
    )
