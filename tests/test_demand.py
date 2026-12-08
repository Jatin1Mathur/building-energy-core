"""Step-2 tests: climate data, solar transposition, monthly heating and cooling need."""

import pytest

from building_energy import calculate_demand, load_building, load_climate
from building_energy.climate import DAYS_IN_MONTH, available_climates
from building_energy.demand import (
    DemandSettings,
    cooling_utilisation_factor,
    heating_utilisation_factor,
)
from building_energy.solar import monthly_irradiation_kwh_m2


@pytest.fixture
def climate():
    return load_climate("freiburg")


@pytest.fixture
def house():
    return load_building("single_family_1970")


# --- climate -----------------------------------------------------------------------------


def test_freiburg_climate_is_bundled(climate):
    assert "freiburg" in available_climates()
    assert sum(climate.global_horizontal_kwh_m2) == pytest.approx(1171)
    assert climate.annual_mean_temperature_c == pytest.approx(11.4, abs=0.1)


def test_unknown_climate_raises():
    with pytest.raises(KeyError):
        load_climate("atlantis")


# --- solar -------------------------------------------------------------------------------


def test_horizontal_passes_through(climate):
    assert monthly_irradiation_kwh_m2(climate, "horizontal") == climate.global_horizontal_kwh_m2


def test_facade_ranking(climate):
    annual = {o: sum(monthly_irradiation_kwh_m2(climate, o)) for o in ["S", "E", "W", "N"]}
    assert annual["S"] > annual["E"] > annual["N"]
    # East and west are mirror images in solar time
    assert annual["E"] == pytest.approx(annual["W"], rel=1e-6)
    # Plausible ranges for vertical facades in southern Germany (kWh/m²a)
    assert 800 < annual["S"] < 1000
    assert 300 < annual["N"] < 480


def test_south_facade_beats_horizontal_in_winter_only(climate):
    south = monthly_irradiation_kwh_m2(climate, "S")
    horizontal = climate.global_horizontal_kwh_m2
    assert south[0] > horizontal[0]  # low winter sun hits vertical glass
    assert south[6] < horizontal[6]  # high summer sun favours the roof


# --- utilisation factors ------------------------------------------------------------------


@pytest.mark.parametrize("a", [1.5, 2.0, 4.0])
def test_utilisation_factor_is_continuous_at_gamma_one(a):
    at_one = heating_utilisation_factor(1.0, a)
    assert heating_utilisation_factor(1.0 - 1e-6, a) == pytest.approx(at_one, rel=1e-4)
    assert heating_utilisation_factor(1.0 + 1e-6, a) == pytest.approx(at_one, rel=1e-4)
    assert cooling_utilisation_factor(1.0 + 1e-6, a) == pytest.approx(at_one, rel=1e-4)


def test_utilisation_factor_limits():
    assert heating_utilisation_factor(0.01, 2.0) == pytest.approx(1.0, abs=1e-3)
    assert heating_utilisation_factor(10.0, 2.0) == pytest.approx(0.1, abs=1e-2)
    # heavier building (larger a) uses gains better
    assert heating_utilisation_factor(1.0, 4.0) > heating_utilisation_factor(1.0, 1.5)


def test_hand_calculated_utilisation():
    # γ = 0.5, a = 2: (1 − 0.25) / (1 − 0.125) = 0.857
    assert heating_utilisation_factor(0.5, 2.0) == pytest.approx(0.75 / 0.875)


# --- monthly balance ------------------------------------------------------------------------


def test_unrenovated_house_is_in_typical_range(house, climate):
    result = calculate_demand(house, climate)
    # German 1970s detached houses, unrenovated: typically 150-250 kWh/(m²a) heating need
    assert 150 < result.heating_need_kwh_per_m2 < 250
    assert result.cooling_need_kwh_per_m2 < 25


def test_january_balance_is_consistent(house, climate):
    jan = calculate_demand(house, climate).months[0]
    losses = jan.transmission_kwh + jan.ventilation_kwh
    gains = jan.internal_gains_kwh + jan.solar_gains_kwh
    assert jan.heating_need_kwh == pytest.approx(losses - jan.heating_utilisation * gains)


def test_internal_gains_hand_calculation(house, climate):
    # 5 W/m² · 160 m² · 744 h = 595.2 kWh in January
    jan = calculate_demand(house, climate).months[0]
    assert jan.internal_gains_kwh == pytest.approx(5 * 160 * 31 * 24 / 1000)


def test_no_heating_in_july(house, climate):
    assert calculate_demand(house, climate).months[6].heating_need_kwh == 0


def test_heating_need_is_winter_dominated(house, climate):
    months = calculate_demand(house, climate).months
    winter = sum(months[m].heating_need_kwh for m in (0, 1, 10, 11))
    summer = sum(months[m].heating_need_kwh for m in (5, 6, 7))
    assert winter > 20 * summer


def test_insulating_walls_reduces_heating_and_keeps_order(house, climate):
    before = calculate_demand(house, climate).heating_need_kwh
    house.elements[0] = house.elements[0].model_copy(update={"u_value": 0.2})
    after = calculate_demand(house, climate).heating_need_kwh
    assert after < 0.75 * before


def test_higher_setpoint_increases_heating(house, climate):
    base = calculate_demand(house, climate).heating_need_kwh
    warm = calculate_demand(house, climate, DemandSettings(heating_setpoint_c=22)).heating_need_kwh
    assert warm > base * 1.1


def test_more_solar_shading_reduces_cooling(house, climate):
    sunny = calculate_demand(house, climate).cooling_need_kwh
    shaded = calculate_demand(house, climate, DemandSettings(shading_factor=0.3)).cooling_need_kwh
    assert shaded < sunny


def test_month_lengths():
    assert sum(DAYS_IN_MONTH) == 365
