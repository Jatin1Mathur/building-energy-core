"""Step-1 tests. Expected values are worked out by hand in LEARNING.md."""

import pytest
from pydantic import ValidationError

from building_energy import (
    Building,
    Element,
    calculate_heat_loss,
    design_heat_load_w,
    transmission_coefficient_w_per_k,
    ventilation_coefficient_w_per_k,
)


@pytest.fixture
def house() -> Building:
    return Building(
        name="1970s house",
        heated_volume_m3=500,
        elements=[
            Element(name="walls", type="wall", area_m2=150, u_value=1.4),
            Element(name="ceiling", type="roof", area_m2=100, u_value=0.8, temperature_factor=0.8),
            Element(name="floor", type="floor", area_m2=100, u_value=1.0, temperature_factor=0.6),
            Element(
                name="windows",
                type="window",
                area_m2=30,
                u_value=2.8,
                orientation="S",
                g_value=0.75,
            ),
        ],
    )


def test_transmission_matches_hand_calculation(house):
    # 210 + 64 + 60 + 84 = 418 W/K elements, + 0.10 · 380 m² = 38 W/K thermal bridges
    assert transmission_coefficient_w_per_k(house) == pytest.approx(456.0)


def test_ventilation_matches_hand_calculation(house):
    # 0.34 · 0.6 · (0.76 · 500) = 77.52 W/K
    assert ventilation_coefficient_w_per_k(house) == pytest.approx(77.52)


def test_design_heat_load(house):
    # (456 + 77.52) · (20 − (−12)) = 17 072.64 W
    assert design_heat_load_w(house, -12) == pytest.approx(17_072.64)


def test_result_summary_is_consistent(house):
    r = calculate_heat_loss(house)
    assert r.total_w_per_k == pytest.approx(r.transmission_w_per_k + r.ventilation_w_per_k)
    assert sum(r.transmission_by_element_w_per_k.values()) == pytest.approx(r.transmission_w_per_k)
    assert r.specific_transmission_w_per_m2k == pytest.approx(456 / 380)


def test_better_windows_reduce_heat_loss(house):
    renovated = house.model_copy(deep=True)
    renovated.elements[3] = Element(
        name="windows", type="window", area_m2=30, u_value=0.9, orientation="S", g_value=0.5
    )
    # 30 m² · (2.8 − 0.9) W/(m²·K) = 57 W/K less
    saved = transmission_coefficient_w_per_k(house) - transmission_coefficient_w_per_k(renovated)
    assert saved == pytest.approx(57.0)


def test_no_air_change_means_no_ventilation_loss(house):
    sealed = house.model_copy(update={"air_change_rate_per_h": 0})
    assert ventilation_coefficient_w_per_k(sealed) == 0


def test_design_temperature_above_indoor_is_rejected(house):
    with pytest.raises(ValueError):
        design_heat_load_w(house, 25)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"area_m2": 0},
        {"area_m2": -5},
        {"u_value": 0},
        {"u_value": 20},
        {"temperature_factor": 1.5},
        {"orientation": "up"},
    ],
)
def test_invalid_element_inputs_are_rejected(kwargs):
    base = {"name": "x", "type": "wall", "area_m2": 10, "u_value": 1.0}
    with pytest.raises(ValidationError):
        Element(**(base | kwargs))


def test_window_without_orientation_is_rejected():
    with pytest.raises(ValidationError, match="orientation"):
        Element(name="w", type="window", area_m2=2, u_value=1.0, g_value=0.5)


def test_duplicate_element_names_are_rejected():
    wall = Element(name="wall", type="wall", area_m2=10, u_value=1.0)
    with pytest.raises(ValidationError, match="unique"):
        Building(name="b", heated_volume_m3=100, elements=[wall, wall])
