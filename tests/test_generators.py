"""Step-3 tests: gas boiler, heat pump COP and seasonal performance."""

import pytest

from building_energy import calculate_demand, load_building, load_climate
from building_energy.generators import GasBoiler, HeatPump, calculate_supply, hot_water_need_kwh


@pytest.fixture(scope="module")
def climate():
    return load_climate()


@pytest.fixture(scope="module")
def demand(climate):
    return calculate_demand(load_building(), climate)


# Typical EN 14511 data-sheet COPs of modern air/water heat pumps (A = air °C, W = water °C)
@pytest.mark.parametrize(
    ("source", "sink", "low", "high"),
    [(7, 35, 4.3, 5.5), (2, 35, 3.6, 4.6), (-7, 35, 2.7, 3.6), (-7, 55, 2.0, 2.7)],
)
def test_cop_matches_typical_data_sheets(source, sink, low, high):
    assert low < HeatPump().cop(source, sink) < high


def test_cop_hand_calculation():
    # 0.45 · (35 + 273.15) / (35 − 7) = 4.952
    assert HeatPump().cop(7, 35) == pytest.approx(0.45 * 308.15 / 28)


def test_cop_falls_with_higher_lift():
    hp = HeatPump()
    assert hp.cop(7, 35) > hp.cop(7, 45) > hp.cop(-7, 45)


def test_heating_curve():
    hp = HeatPump(design_flow_temperature_c=55)
    assert hp.flow_temperature_c(-12, -12) == pytest.approx(55)
    assert hp.flow_temperature_c(4, -12) == pytest.approx(37.5)  # halfway: 20 + 0.5 · 35
    assert hp.flow_temperature_c(18, -12) == pytest.approx(25)  # clipped at the minimum


def test_boiler_final_energy(demand, climate):
    supply = calculate_supply(demand, GasBoiler(seasonal_efficiency=0.9), climate)
    assert supply.final_energy_kwh["gas"] == pytest.approx(supply.total_heat_kwh / 0.9)
    assert supply.final_energy_kwh["electricity"] == 0
    assert supply.seasonal_performance == pytest.approx(0.9)


def test_hot_water_is_12_5_kwh_per_m2(demand):
    assert sum(hot_water_need_kwh(160)) == pytest.approx(12.5 * 160)


def test_heat_pump_scop_matches_field_data(demand, climate):
    """Fraunhofer ISE field test, air-source HPs in existing houses: mean JAZ 3.4, range 2.6-4.9."""
    scop = calculate_supply(demand, HeatPump(design_flow_temperature_c=55), climate)
    assert 2.6 < scop.seasonal_performance < 4.9
    assert scop.seasonal_performance == pytest.approx(3.4, abs=0.3)


def test_lower_flow_temperature_improves_scop(demand, climate):
    scops = [
        calculate_supply(
            demand, HeatPump(design_flow_temperature_c=t), climate
        ).seasonal_performance
        for t in (55, 45, 35)
    ]
    assert scops[0] < scops[1] < scops[2]


def test_heat_pump_uses_less_final_energy_than_boiler(demand, climate):
    hp = calculate_supply(demand, HeatPump(), climate)
    boiler = calculate_supply(demand, GasBoiler(), climate)
    assert hp.final_energy_kwh["electricity"] < boiler.final_energy_kwh["gas"] / 3
