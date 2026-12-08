"""Heat generators: from useful heat (need) to delivered (final) energy (step 3).

Two systems are modelled:

* Gas boiler: final energy = heat / seasonal efficiency.
* Air-source heat pump: electricity = heat / COP. The COP depends on the temperature lift
  between the heat source (outdoor air) and the heat sink (heating flow temperature):

      COP = η_C · T_sink / (T_sink − T_source)        temperatures in kelvin

  η_C ("Carnot efficiency", Gütegrad) is the share of the ideal Carnot COP a real unit reaches;
  0.45 reproduces typical EN 14511 data-sheet points (see tests).
  The flow temperature follows a heating curve: high on cold days, low on mild days. This is
  why insulation helps heat pumps twice: less heat is needed, and at a lower flow temperature.

A data-sheet COP is measured in steady state. In real operation defrosting, on/off cycling,
pumps, controls and storage losses lower it. A ``system_factor`` of 0.75 calibrates the model to
field data: Fraunhofer ISE measured an average seasonal COP (JAZ) of 3.4 (range 2.6 - 4.9) for
air-source heat pumps in existing German houses (project "WP-QS im Bestand", 2025).

Domestic hot water (DHW) is added as a flat 12.5 kWh/(m²a) (DIN V 4701-10, residential).
Limitation: the COP is evaluated at the monthly mean temperature; the system factor absorbs
part of the error against an hourly simulation.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from building_energy.climate import HOURS_IN_MONTH, MonthlyClimate
from building_energy.demand import DemandResult

KELVIN = 273.15
DHW_NEED_KWH_PER_M2A = 12.5


class GasBoiler(BaseModel):
    kind: Literal["gas_boiler"] = "gas_boiler"
    label: str = "Gas condensing boiler"
    seasonal_efficiency: float = Field(default=0.92, gt=0.5, le=1.1)
    new_installation: bool = True  # new boilers fall under the GModG bio-fuel quota

    def monthly_final_energy_kwh(
        self, heat_kwh: list[float], dhw_kwh: list[float], climate: MonthlyClimate
    ) -> dict[str, list[float]]:
        gas = [(h + w) / self.seasonal_efficiency for h, w in zip(heat_kwh, dhw_kwh, strict=True)]
        return {"gas": gas, "electricity": [0.0] * 12}


class HeatPump(BaseModel):
    kind: Literal["heat_pump"] = "heat_pump"
    label: str = "Air-source heat pump"
    carnot_efficiency: float = Field(default=0.45, gt=0.2, lt=0.7)
    design_flow_temperature_c: float = Field(default=55, ge=30, le=75)
    min_flow_temperature_c: float = Field(default=25, ge=20, le=40)
    dhw_temperature_c: float = Field(default=50, ge=40, le=65)
    system_factor: float = Field(default=0.75, gt=0.4, le=1.0)
    indoor_temperature_c: float = 20.0

    def flow_temperature_c(self, outdoor_c: float, design_outdoor_c: float) -> float:
        """Linear heating curve between (θ_e = θ_i → θ_i) and (θ_e,design → θ_flow,design)."""
        share = (self.indoor_temperature_c - outdoor_c) / (
            self.indoor_temperature_c - design_outdoor_c
        )
        flow = self.indoor_temperature_c + share * (
            self.design_flow_temperature_c - self.indoor_temperature_c
        )
        return max(flow, self.min_flow_temperature_c)

    def cop(self, source_c: float, sink_c: float) -> float:
        """Steady-state (data-sheet) COP from source and sink temperatures."""
        lift = max(sink_c - source_c, 5.0)  # avoid unrealistic COPs at tiny lifts
        return self.carnot_efficiency * (sink_c + KELVIN) / lift

    def monthly_final_energy_kwh(
        self, heat_kwh: list[float], dhw_kwh: list[float], climate: MonthlyClimate
    ) -> dict[str, list[float]]:
        electricity = []
        for m in range(12):
            theta_e = climate.temperatures_c[m]
            flow = self.flow_temperature_c(theta_e, climate.design_temperature_c)
            space = heat_kwh[m] / (self.cop(theta_e, flow) * self.system_factor)
            water = dhw_kwh[m] / (self.cop(theta_e, self.dhw_temperature_c) * self.system_factor)
            electricity.append(space + water)
        return {"gas": [0.0] * 12, "electricity": electricity}


HeatGenerator = Annotated[GasBoiler | HeatPump, Field(discriminator="kind")]


class SupplyResult(BaseModel):
    generator: str
    space_heating_kwh: float
    hot_water_kwh: float
    final_energy_kwh: dict[str, float]
    monthly_final_energy_kwh: dict[str, list[float]]

    @property
    def total_heat_kwh(self) -> float:
        return self.space_heating_kwh + self.hot_water_kwh

    @property
    def seasonal_performance(self) -> float:
        """Delivered heat / final energy (SCOP for heat pumps, efficiency for boilers)."""
        return self.total_heat_kwh / sum(self.final_energy_kwh.values())


def hot_water_need_kwh(floor_area_m2: float) -> list[float]:
    """Monthly DHW need, distributed by month length."""
    annual = DHW_NEED_KWH_PER_M2A * floor_area_m2
    return [annual * h / sum(HOURS_IN_MONTH) for h in HOURS_IN_MONTH]


def calculate_supply(
    demand: DemandResult, generator: GasBoiler | HeatPump, climate: MonthlyClimate
) -> SupplyResult:
    """Final energy per carrier for covering space heating and hot water."""
    heat = [m.heating_need_kwh for m in demand.months]
    dhw = hot_water_need_kwh(demand.floor_area_m2)
    monthly = generator.monthly_final_energy_kwh(heat, dhw, climate)
    return SupplyResult(
        generator=generator.label,
        space_heating_kwh=sum(heat),
        hot_water_kwh=sum(dhw),
        final_energy_kwh={carrier: sum(v) for carrier, v in monthly.items()},
        monthly_final_energy_kwh=monthly,
    )
