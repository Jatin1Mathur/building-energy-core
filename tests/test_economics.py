"""Step-5 tests: VDI 2067 maths, BEG funding rules, GModG quota, price scenarios, options."""

from datetime import date

import pytest

from building_energy import load_building, load_climate
from building_energy.economics import (
    Applicant,
    EconomicSettings,
    annuity_factor,
    bio_fuel_share,
    funding_amount_eur,
    funding_rates,
    load_prices,
    present_value,
    price_dynamic_factor,
    residual_value,
)
from building_energy.options import compare_options, load_option_set

# --- VDI 2067 financial maths ----------------------------------------------------------------


def test_annuity_factor_hand_calculation():
    # i = 3 %, T = 20: 0.03 / (1 − 1.03^−20) = 0.067216
    assert annuity_factor(0.03, 20) == pytest.approx(0.0672157, rel=1e-6)
    assert annuity_factor(0.0, 20) == pytest.approx(1 / 20)


def test_annuity_repays_the_investment():
    a = annuity_factor(0.03, 20)
    assert present_value([1000 * a] * 20, 0.03) == pytest.approx(1000)


@pytest.mark.parametrize("r", [0.0, 0.02, 0.03, 0.05])
def test_price_dynamic_factor_equals_explicit_discounting(r):
    """A_V1 · a · b must equal the annuity of the explicitly discounted rising payments."""
    i, years, first = 0.03, 20, 1000.0
    explicit = present_value([first * (1 + r) ** t for t in range(years)], i)
    assert first * price_dynamic_factor(r, i, years) == pytest.approx(explicit)


def test_residual_value():
    assert residual_value(40000, 40, 20) == pytest.approx(20000)
    assert residual_value(30000, 18, 20) == 0


# --- GModG bio-fuel quota ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("year", "share"),
    [(2027, 0), (2028, 0), (2029, 0.10), (2032, 0.15), (2035, 0.30), (2046, 0.60)],
)
def test_bio_fuel_quota(year, share):
    assert bio_fuel_share(year) == share


# --- BEG funding ------------------------------------------------------------------------------


def test_heat_pump_funding_december_2026():
    rates = funding_rates("heating", Applicant(), date(2026, 12, 15))
    assert rates.rate == pytest.approx(0.30 + 0.16)
    assert rates.eligible_cost_cap_eur == 28000
    assert funding_amount_eur(30000, rates) == pytest.approx(28000 * 0.46)


def test_heat_pump_funding_after_reform_steps():
    rates = funding_rates("heating", Applicant(), date(2027, 3, 1))
    assert rates.breakdown == {"base": 0.15, "eu_value_added": 0.15, "climate_speed": 0.12}
    assert rates.eligible_cost_cap_eur == 27250
    late = funding_rates("heating", Applicant(eu_made_heat_pump=False), date(2031, 1, 1))
    assert late.rate == pytest.approx(0.15)
    assert late.eligible_cost_cap_eur == 22000


def test_income_bonus_and_caps():
    low = funding_rates("heating", Applicant(taxable_income_eur=25000), date(2026, 12, 15))
    assert low.rate == pytest.approx(0.80)  # 0.30 + 0.16 + 0.40 = 0.86, capped at 80 %
    mid = funding_rates("heating", Applicant(taxable_income_eur=45000), date(2026, 12, 15))
    assert mid.rate == pytest.approx(0.56)
    child = funding_rates(
        "heating", Applicant(taxable_income_eur=45000, has_minor_child=True), date(2026, 12, 15)
    )
    assert child.rate == pytest.approx(0.70)  # 0.30 + 0.16 + 0.30 = 0.76, capped at 70 %


def test_landlord_gets_no_speed_or_income_bonus():
    rates = funding_rates(
        "heating", Applicant(owner_occupied=False, taxable_income_eur=20000), date(2026, 12, 15)
    )
    assert rates.rate == pytest.approx(0.30)


def test_envelope_funding_with_and_without_isfp():
    plain = funding_rates("envelope", Applicant(), date(2026, 12, 15))
    isfp = funding_rates("envelope", Applicant(has_isfp=True), date(2026, 12, 15))
    assert funding_amount_eur(70000, plain) == pytest.approx(30000 * 0.15)
    assert funding_amount_eur(70000, isfp) == pytest.approx(60000 * 0.20)


def test_unknown_funding_date_raises():
    with pytest.raises(ValueError):
        funding_rates("heating", Applicant(), date(2020, 1, 1))


# --- prices -----------------------------------------------------------------------------------


def test_co2_price_interpolation():
    medium = load_prices().scenarios["medium"]
    assert medium.co2_price(2027) == 65
    assert medium.co2_price(2028) == 95
    assert medium.co2_price(2030) == pytest.approx(95 + (150 - 95) * 2 / 7)
    assert medium.co2_price(2060) == 200


def test_scenarios_are_ordered():
    s = load_prices().scenarios
    assert s["low"].co2_price(2040) < s["medium"].co2_price(2040) < s["high"].co2_price(2040)


# --- end-to-end option comparison -------------------------------------------------------------


@pytest.fixture(scope="module")
def results():
    return {
        name: {
            r.name[0]: r
            for r in compare_options(
                load_building(), load_climate(), load_option_set(), load_prices().scenarios[name]
            )
        }
        for name in ("low", "medium", "high")
    }


def test_envelope_cuts_heating_need_by_more_than_70_percent(results):
    r = results["medium"]
    assert r["E"].heating_need_kwh_per_m2 < 0.3 * r["A"].heating_need_kwh_per_m2


def test_heat_pump_cuts_co2_by_more_than_half(results):
    r = results["medium"]
    assert r["C"].co2_t_per_year < 0.5 * r["A"].co2_t_per_year
    assert r["E"].co2_t_per_year == min(x.co2_t_per_year for x in r.values())


def test_new_gas_boiler_pays_bio_quota_and_no_funding(results):
    b = results["medium"]["B"]
    assert b.funding_eur == 0
    assert b.bio_premium_eur_per_year > 0
    assert results["medium"]["A"].bio_premium_eur_per_year == 0  # existing boiler: no quota


def test_total_cost_is_sum_of_parts(results):
    for r in results["medium"].values():
        parts = (
            r.capital_eur_per_year
            + r.maintenance_eur_per_year
            + r.energy_eur_per_year
            + r.co2_price_eur_per_year
            + r.bio_premium_eur_per_year
        )
        assert r.total_eur_per_year == pytest.approx(parts)


def test_higher_prices_hurt_gas_more_than_heat_pump(results):
    gas_increase = results["high"]["B"].total_eur_per_year - results["low"]["B"].total_eur_per_year
    hp_increase = results["high"]["C"].total_eur_per_year - results["low"]["C"].total_eur_per_year
    assert gas_increase > 3 * hp_increase


def test_shorter_period_raises_capital_annuity():
    def capital(years):
        res = compare_options(
            load_building(),
            load_climate(),
            load_option_set(),
            load_prices().scenarios["medium"],
            settings=EconomicSettings(period_years=years),
        )
        return res[2].capital_eur_per_year  # option C, heat pump

    assert capital(10) > capital(20)
