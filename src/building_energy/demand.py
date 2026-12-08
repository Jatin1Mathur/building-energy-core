"""Monthly heating and cooling energy need (step 2).

Monthly quasi-steady-state method as used in DIN EN ISO 52016-1 (monthly method) and its
predecessor ISO 13790. For each month:

    Q_ht = H · (θ_set − θ_e) · t                  heat transfer (losses), kWh
    Q_gn = Q_int + Q_sol                           gains, kWh
    Q_H  = Q_ht,H − η_H,gn · Q_gn                  heating need
    Q_C  = Q_gn − η_C,ls · Q_ht,C                  cooling need

The utilisation factors η say how much of the gains (heating) or losses (cooling) are useful.
They depend on the gain/loss ratio γ and on the building's thermal inertia, expressed by the
time constant τ = C_m / H. A heavy building stores daytime solar gains and uses more of them.

This is an educational implementation, not a certified calculation for energy certificates.
"""

from pydantic import BaseModel, Field

from building_energy.building import Building, ElementType
from building_energy.climate import HOURS_IN_MONTH, MonthlyClimate
from building_energy.heat_loss import (
    transmission_coefficient_w_per_k,
    ventilation_coefficient_w_per_k,
)
from building_energy.solar import monthly_irradiation_kwh_m2

# Numerical parameters of the utilisation factor (ISO 13790 monthly method, continuous use)
A_0 = 1.0
TAU_0_H = 15.0


class DemandSettings(BaseModel):
    """Use conditions. Defaults are typical residential values."""

    heating_setpoint_c: float = Field(default=20.0, ge=15, le=24)
    cooling_setpoint_c: float = Field(default=26.0, ge=22, le=30)
    internal_gains_w_per_m2: float = Field(default=5.0, ge=0, le=20)  # DIN V 4108-6 residential
    # Reduction of solar gains through windows: frame share, shading, non-perpendicular incidence
    frame_factor: float = Field(default=0.7, gt=0, le=1)  # glazed share of the window area
    shading_factor: float = Field(default=0.9, gt=0, le=1)
    incidence_factor: float = Field(default=0.9, gt=0, le=1)


def heating_utilisation_factor(gamma: float, a: float) -> float:
    """η_H,gn: share of gains that reduce the heating need."""
    if gamma <= 0:
        return 1.0
    if abs(gamma - 1) < 1e-9:
        return a / (a + 1)
    return (1 - gamma**a) / (1 - gamma ** (a + 1))


def cooling_utilisation_factor(gamma: float, a: float) -> float:
    """η_C,ls: share of losses that reduce the cooling need. γ = Q_gn / Q_ht,C."""
    if gamma <= 0:  # outside warmer than the set-point: losses are negative, η = 1 by definition
        return 1.0
    if abs(gamma - 1) < 1e-9:
        return a / (a + 1)
    return (1 - gamma ** (-a)) / (1 - gamma ** (-(a + 1)))


class MonthResult(BaseModel):
    month: int
    outdoor_temperature_c: float
    transmission_kwh: float
    ventilation_kwh: float
    internal_gains_kwh: float
    solar_gains_kwh: float
    heating_utilisation: float
    heating_need_kwh: float
    cooling_need_kwh: float


class DemandResult(BaseModel):
    building: str
    climate: str
    floor_area_m2: float
    time_constant_h: float
    months: list[MonthResult]

    @property
    def heating_need_kwh(self) -> float:
        return sum(m.heating_need_kwh for m in self.months)

    @property
    def cooling_need_kwh(self) -> float:
        return sum(m.cooling_need_kwh for m in self.months)

    @property
    def heating_need_kwh_per_m2(self) -> float:
        return self.heating_need_kwh / self.floor_area_m2

    @property
    def cooling_need_kwh_per_m2(self) -> float:
        return self.cooling_need_kwh / self.floor_area_m2

    def summary(self) -> dict[str, float]:
        return {
            "heating_need_kwh": round(self.heating_need_kwh, 1),
            "cooling_need_kwh": round(self.cooling_need_kwh, 1),
            "heating_need_kwh_per_m2": round(self.heating_need_kwh_per_m2, 1),
            "cooling_need_kwh_per_m2": round(self.cooling_need_kwh_per_m2, 1),
        }


def solar_gains_kwh(
    building: Building, climate: MonthlyClimate, settings: DemandSettings
) -> list[float]:
    """Monthly solar gains through all windows in kWh."""
    gains = [0.0] * 12
    reduction = settings.frame_factor * settings.shading_factor * settings.incidence_factor
    for element in building.elements:
        if element.type != ElementType.WINDOW:
            continue
        irradiation = monthly_irradiation_kwh_m2(climate, element.orientation)
        for m in range(12):
            gains[m] += irradiation[m] * element.area_m2 * element.g_value * reduction
    return gains


def calculate_demand(
    building: Building, climate: MonthlyClimate, settings: DemandSettings | None = None
) -> DemandResult:
    """Monthly heating and cooling need of a building at a site."""
    settings = settings or DemandSettings()
    h_tr = transmission_coefficient_w_per_k(building)
    h_ve = ventilation_coefficient_w_per_k(building)
    h = h_tr + h_ve
    tau = building.internal_heat_capacity_wh_per_k / h
    a = A_0 + tau / TAU_0_H
    solar = solar_gains_kwh(building, climate, settings)
    area = building.useful_floor_area_m2

    months = []
    for m in range(12):
        t_h = HOURS_IN_MONTH[m]
        theta_e = climate.temperatures_c[m]
        q_int = settings.internal_gains_w_per_m2 * area * t_h / 1000
        q_gn = q_int + solar[m]

        dt_heat = settings.heating_setpoint_c - theta_e
        q_tr_h = h_tr * dt_heat * t_h / 1000
        q_ve_h = h_ve * dt_heat * t_h / 1000
        q_ht_h = q_tr_h + q_ve_h
        if q_ht_h > 0:
            eta_h = heating_utilisation_factor(q_gn / q_ht_h, a)
            q_heat = max(q_ht_h - eta_h * q_gn, 0.0)
        else:
            eta_h, q_heat = 0.0, 0.0

        q_ht_c = h * (settings.cooling_setpoint_c - theta_e) * t_h / 1000
        gamma_c = q_gn / q_ht_c if q_ht_c != 0 else -1.0
        eta_c = cooling_utilisation_factor(gamma_c, a)
        q_cool = max(q_gn - eta_c * q_ht_c, 0.0)

        months.append(
            MonthResult(
                month=m + 1,
                outdoor_temperature_c=theta_e,
                transmission_kwh=q_tr_h,
                ventilation_kwh=q_ve_h,
                internal_gains_kwh=q_int,
                solar_gains_kwh=solar[m],
                heating_utilisation=eta_h,
                heating_need_kwh=q_heat,
                cooling_need_kwh=q_cool,
            )
        )
    return DemandResult(
        building=building.name,
        climate=climate.name,
        floor_area_m2=area,
        time_constant_h=tau,
        months=months,
    )
