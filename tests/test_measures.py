"""Step-4 tests: renovation measures as composable components."""

import pytest

from building_energy import ElementType, load_building
from building_energy.generators import GasBoiler, HeatPump
from building_energy.measures import (
    InsulateElements,
    ReplaceHeating,
    ReplaceWindows,
    Variant,
    apply_measures,
)


@pytest.fixture
def variant():
    return Variant(building=load_building(), generator=GasBoiler(seasonal_efficiency=0.8))


def wall_insulation(**kw):
    defaults = dict(label="ETICS", element_type="wall", thickness_m=0.16, cost_eur_per_m2=200)
    return InsulateElements(**(defaults | kw))


def test_insulation_u_value_hand_calculation(variant):
    # 1 / (1/1.4 + 0.16/0.035) = 1 / (0.714 + 4.571) = 0.189 W/(m²K)
    after = wall_insulation().apply(variant)
    wall = next(e for e in after.building.elements if e.type == ElementType.WALL)
    assert wall.u_value == pytest.approx(1 / (1 / 1.4 + 0.16 / 0.035))


def test_insulation_only_touches_its_element_type(variant):
    after = wall_insulation().apply(variant)
    for before_e, after_e in zip(variant.building.elements, after.building.elements, strict=True):
        if before_e.type != ElementType.WALL:
            assert after_e == before_e


def test_measures_do_not_mutate_input(variant):
    original = variant.model_copy(deep=True)
    wall_insulation().apply(variant)
    assert variant == original


def test_insulation_cost_uses_element_area(variant):
    assert wall_insulation().investment_eur(variant) == pytest.approx(150 * 200)


def test_window_replacement(variant):
    m = ReplaceWindows(
        label="triple", u_value=0.95, g_value=0.5, air_change_rate_after=0.6, cost_eur_per_m2=850
    )
    after = m.apply(variant)
    windows = [e for e in after.building.elements if e.type == ElementType.WINDOW]
    assert all(w.u_value == 0.95 and w.g_value == 0.5 for w in windows)
    assert after.building.air_change_rate_per_h == 0.6
    assert m.investment_eur(variant) == pytest.approx(30 * 850)


def test_insulating_windows_is_rejected(variant):
    with pytest.raises(ValueError):
        wall_insulation(element_type="window").investment_eur(variant)


def test_heating_replacement_and_funding_category(variant):
    hp = ReplaceHeating(label="HP", generator=HeatPump(), investment_eur=30000)
    boiler = ReplaceHeating(
        label="boiler", generator=GasBoiler(new_installation=False), investment_eur=13000
    )
    assert isinstance(hp.apply(variant).generator, HeatPump)
    assert hp.funding_category == "heating"
    assert boiler.funding_category is None  # gas boilers get no BEG funding
    assert boiler.apply(variant).generator.new_installation  # new boiler falls under GModG


def test_measures_compose_in_sequence(variant):
    measures = [
        wall_insulation(),
        ReplaceWindows(label="w", u_value=0.95, g_value=0.5, cost_eur_per_m2=850),
        ReplaceHeating(label="HP", generator=HeatPump(), investment_eur=30000),
    ]
    final, applied = apply_measures(variant, measures)
    assert [a.label for a in applied] == ["ETICS", "w", "HP"]
    assert sum(a.investment_eur for a in applied) == pytest.approx(30000 + 25500 + 30000)
    assert isinstance(final.generator, HeatPump)
    assert [a.category for a in applied] == ["envelope", "envelope", "heating"]


def test_measures_load_from_dicts():
    from pydantic import TypeAdapter

    from building_energy.measures import Measure

    m = TypeAdapter(Measure).validate_python(
        {"kind": "heating", "label": "HP", "investment_eur": 1, "generator": {"kind": "heat_pump"}}
    )
    assert isinstance(m, ReplaceHeating)
