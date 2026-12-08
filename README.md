# Building Energy Core

![ci](https://github.com/Jatin1Mathur/building-energy-core/actions/workflows/ci.yml/badge.svg)

A Python **calculation core for building renovation planning**: how much energy a building needs
for heating and cooling, what a new heating system or insulation changes, and what each option
costs over its lifetime, including funding and energy price scenarios.

Study guide with every formula worked by hand: **[LEARNING.md](LEARNING.md)**.

## Roadmap

| Step | Block | Status |
|---|---|---|
| 1 | Building model, transmission and ventilation heat loss (H_T, H_V), simplified heat load | done |
| 2 | Monthly heating and cooling demand, DIN EN ISO 52016-1 monthly method, climate data | next |
| 3 | Heat generators: gas boiler vs. air-source heat pump (temperature-dependent COP) | |
| 4 | Renovation measures as composable components | |
| 5 | Economics: VDI 2067 annuity method, BEG funding, energy/CO₂ price scenarios, GModG rules | |
| 6 | FastAPI service, Docker | |
| 7 | Validation report and design decisions | |

## Step 1 result: unrenovated 1970s single-family house

```
python examples/single_family_house_1970.py
```

| Element | H in W/K | Share |
|---|---|---|
| External walls (150 m², U = 1.4) | 210.0 | 46.1 % |
| Windows (30 m², U = 2.8) | 84.0 | 18.4 % |
| Top-floor ceiling (100 m², U = 0.8, b = 0.8) | 64.0 | 14.0 % |
| Cellar ceiling (100 m², U = 1.0, b = 0.6) | 60.0 | 13.2 % |
| Thermal bridges (ΔU_WB = 0.10 on 380 m²) | 38.0 | 8.3 % |
| **Transmission H_T** | **456.0** | |
| Ventilation H_V (n = 0.6 1/h) | 77.5 | |
| **Total H** | **533.5** | |

Specific transmission loss H'_T = **1.20 W/(m²·K)**; simplified heat load at −12 °C: **17.1 kW**.
The walls cause almost half of the transmission loss, so wall insulation is the first measure
to test in step 4.

## Run

```bash
pip install -e ".[dev]"
pytest -q          # tests check every number against the hand calculation
ruff check .
```

## Project structure

```
src/building_energy/
  building.py     Pydantic input model: elements, volume, air change, thermal bridges
  heat_loss.py    H_T, H_V, heat load, result summary
examples/         runnable example buildings
tests/            pytest, expected values from LEARNING.md
```
