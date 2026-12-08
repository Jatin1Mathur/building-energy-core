"""Monthly solar irradiation on vertical facades from monthly horizontal data.

Climate normals give only global irradiation on a horizontal surface. Windows are vertical
and face a direction, so the horizontal value has to be converted ("transposed").
Method (Duffie & Beckman, Solar Engineering of Thermal Processes, ch. 1-2):

1. For a representative day of each month, compute the sun position and the extraterrestrial
   irradiation H_0. The clearness index K_T = H / H_0 says how much reaches the ground.
2. Split the daily global irradiation into diffuse and beam parts with the Erbs correlation.
3. Distribute both over the day (Collares-Pereira & Rabl for global, Liu & Jordan for diffuse).
4. Transpose every time step onto the facade with the isotropic sky model:
   I_T = I_b · R_b + I_d · (1 + cos β)/2 + I · ρ_g · (1 − cos β)/2
5. Sum up and scale to the month.

Everything is vectorised with NumPy over the time steps of the day.
"""

import numpy as np

from building_energy.climate import DAYS_IN_MONTH, MonthlyClimate

SOLAR_CONSTANT_W_M2 = 1367.0
# Klein (1977): days whose extraterrestrial irradiation is closest to the monthly mean
REPRESENTATIVE_DAYS = (17, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344)
# Surface azimuth γ in degrees, Duffie & Beckman convention: 0 = south, east negative, west positive
AZIMUTH_DEG = {"S": 0, "SW": 45, "W": 90, "NW": 135, "N": 180, "NE": -135, "E": -90, "SE": -45}
GROUND_REFLECTANCE = 0.2
_STEP_H = 0.1  # time step in hours
_MIN_SUN_ELEVATION_DEG = 2.0  # below this, beam on tilted surfaces is set to zero (R_b explodes)


def _diffuse_fraction(k_t: float, sunset_hour_angle_deg: float) -> float:
    """Erbs et al. (1982) monthly-average diffuse fraction H_d / H."""
    k = float(np.clip(k_t, 0.3, 0.8))
    if sunset_hour_angle_deg <= 81.4:
        return 1.391 - 3.560 * k + 4.189 * k**2 - 2.137 * k**3
    return 1.311 - 3.022 * k + 3.427 * k**2 - 1.821 * k**3


def _month_on_facade(
    latitude_deg: float,
    day_of_year: int,
    horizontal_daily_wh_m2: float,
    slope_deg: float,
    azimuth_deg: float,
) -> float:
    """Mean daily irradiation on one surface in Wh/m² for one month."""
    phi = np.radians(latitude_deg)
    beta = np.radians(slope_deg)
    gamma = np.radians(azimuth_deg)
    delta = np.radians(23.45 * np.sin(np.radians(360 * (284 + day_of_year) / 365)))

    cos_ws = np.clip(-np.tan(phi) * np.tan(delta), -1, 1)
    ws = np.arccos(cos_ws)  # sunset hour angle (rad)
    hours = np.arange(-12 + _STEP_H / 2, 12, _STEP_H)
    omega = np.radians(15 * hours)  # hour angle, solar noon = 0

    cos_z = np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.cos(omega)
    g_on = SOLAR_CONSTANT_W_M2 * (1 + 0.033 * np.cos(np.radians(360 * day_of_year / 365)))
    h0 = float(np.sum(g_on * np.clip(cos_z, 0, None)) * _STEP_H)  # extraterrestrial, Wh/m²
    k_t = horizontal_daily_wh_m2 / h0
    h_d = _diffuse_fraction(k_t, np.degrees(ws)) * horizontal_daily_wh_m2

    # Hourly distribution of global (r_t) and diffuse (r_d), zero outside daylight
    denom = np.sin(ws) - ws * np.cos(ws)
    shape = np.clip(np.cos(omega) - cos_ws, 0, None) / denom
    a = 0.409 + 0.5016 * np.sin(ws - np.radians(60))
    b = 0.6609 - 0.4767 * np.sin(ws - np.radians(60))
    r_t = (a + b * np.cos(omega)) * shape
    r_d = shape
    # Normalise so the day sums exactly to the input totals
    i_glob = horizontal_daily_wh_m2 * r_t / (np.sum(r_t) * _STEP_H)
    i_diff = h_d * r_d / (np.sum(r_d) * _STEP_H)
    i_beam = np.clip(i_glob - i_diff, 0, None)

    cos_theta = (
        np.sin(delta) * np.sin(phi) * np.cos(beta)
        - np.sin(delta) * np.cos(phi) * np.sin(beta) * np.cos(gamma)
        + np.cos(delta) * np.cos(phi) * np.cos(beta) * np.cos(omega)
        + np.cos(delta) * np.sin(phi) * np.sin(beta) * np.cos(gamma) * np.cos(omega)
        + np.cos(delta) * np.sin(beta) * np.sin(gamma) * np.sin(omega)
    )
    sun_up = cos_z > np.sin(np.radians(_MIN_SUN_ELEVATION_DEG))
    r_b = np.where(sun_up, np.clip(cos_theta, 0, None) / np.where(sun_up, cos_z, 1), 0)

    on_surface = (
        i_beam * r_b
        + i_diff * (1 + np.cos(beta)) / 2
        + i_glob * GROUND_REFLECTANCE * (1 - np.cos(beta)) / 2
    )
    return float(np.sum(on_surface) * _STEP_H)


def monthly_irradiation_kwh_m2(climate: MonthlyClimate, orientation: str) -> list[float]:
    """Monthly irradiation on a surface in kWh/m².

    ``orientation`` is a compass direction for vertical facades (``"S"``, ``"NE"``, ...)
    or ``"horizontal"`` (returns the input data unchanged).
    """
    if orientation == "horizontal":
        return list(climate.global_horizontal_kwh_m2)
    if orientation not in AZIMUTH_DEG:
        raise ValueError(f"unknown orientation '{orientation}'")
    result = []
    for month, days in enumerate(DAYS_IN_MONTH):
        daily_wh = climate.global_horizontal_kwh_m2[month] * 1000 / days
        on_facade = _month_on_facade(
            climate.latitude_deg,
            REPRESENTATIVE_DAYS[month],
            daily_wh,
            90.0,
            AZIMUTH_DEG[orientation],
        )
        result.append(on_facade * days / 1000)
    return result
