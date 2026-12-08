# Building Energy Core

![ci](https://github.com/Jatin1Mathur/building-energy-core/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/Python-3.11%20|%203.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-service-009688?logo=fastapi&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

A Python **calculation core for building renovation planning**. For a building at a real site it
answers the questions a building owner asks before renovating:

* How much energy does the building need for **heating and cooling**, month by month?
* What changes with **insulation, new windows or a heat pump**?
* What does each option **cost per year over 20 years**, after **BEG funding**, under different
  **energy and CO₂ price scenarios**, and with the new **GModG** rules for gas heating?

The core is a typed library with all assumptions in versioned YAML, covered by 90+ tests
against hand calculations and field data, and exposed as a **FastAPI service** in Docker.

Study guide with every formula worked by hand and interview questions: **[LEARNING.md](LEARNING.md)**

## Result: 1970s single-family house in Freiburg

![Option costs](reports/option_costs.png)

| Option | Heating need kWh/(m²a) | Efficiency / SCOP | Investment € | Funding € | Total €/a | CO₂ t/a |
|---|---|---|---|---|---|---|
| A - Keep existing boiler (reference) | 193 | 0.80 | 0 | 0 | 6,662 | 8.3 |
| B - New gas boiler | 193 | 0.92 | 13,000 | 0 | 7,026 | 7.2 |
| **C - Heat pump, radiators 55 °C** | 193 | **3.50** | 30,000 | 12,880 | **4,909** | 3.4 |
| D - Envelope + new gas boiler | 46 | 0.92 | 81,500 | 4,500 | 6,214 | 2.0 |
| **E - Envelope + heat pump 45 °C** | **46** | 3.59 | 95,500 | 16,920 | 5,837 | **0.9** |

Medium price scenario, 20 years, 3 % interest, application in December 2026. Full report with all
scenarios and monthly values: [reports/results.md](reports/results.md).

**What the numbers show**

* **The heat pump alone is the cheapest option in every price scenario** (4,700 – 5,100 €/a),
  even with 55 °C radiators. With 46 % BEG funding it costs less per year than a new gas boiler.
* **A new gas boiler is the most expensive option** in the medium scenario. Rising CO₂ prices
  (ETS 2 from 2028) and the GModG bio-fuel quota (10 % from 2029 rising to 60 % in 2040) add
  about 1,400 €/a.
* **Envelope renovation cuts the heating need by 76 %** (193 → 46 kWh/m²a) and the heat load
  from 17.5 to 6.4 kW, and gives the lowest CO₂ (0.9 t/a). Financially it pays off when the
  facade needs work anyway; then only the extra cost of insulating counts.
* **Gas options are price-sensitive, heat pump options are not**: from low to high scenario,
  option B rises by 2,300 €/a, option C by 400 €/a.

## What is modelled

| Step | Module | Method |
|---|---|---|
| 1 | `heat_loss.py` | Transmission H_T = Σ b·U·A + ΔU_WB·A, ventilation H_V = 0.34·n·V |
| 2 | `demand.py`, `solar.py`, `climate.py` | Monthly heating **and cooling** need, quasi-steady-state method of DIN EN ISO 52016-1 / ISO 13790 with gain/loss utilisation factors; solar transposition onto facades (Erbs diffuse split, isotropic sky); DWD 1991-2020 climate normals for Freiburg |
| 3 | `generators.py` | Gas boiler; air-source heat pump with Carnot-based COP, heating curve and DHW, calibrated to Fraunhofer ISE field data (SCOP 3.4) |
| 4 | `measures.py` | Insulation, windows, heating replacement as composable components (one `apply()` interface, discriminated union from YAML) |
| 5 | `economics.py`, `options.py` | VDI 2067 annuity method, residual values, BEG EM funding schedule (July 2026 reform), energy/CO₂ price scenarios, GModG bio-fuel quota |
| 6 | `api.py` | FastAPI: `/v1/heat-loss`, `/v1/demand`, `/v1/funding/{category}`, `/v1/options/compare` |
| 7 | `scripts/make_report.py` | Report and charts |

## Validation

| Check | Expected | Model |
|---|---|---|
| Heat loss of the example house | hand calculation in LEARNING.md | exact (tests) |
| Heating need, unrenovated 1970s house | 150 – 250 kWh/(m²a), typical German stock | 193 |
| Annual irradiation, south / north facade, Freiburg | ~800 – 1,000 / ~300 – 480 kWh/m² | 899 / 421 |
| Heat pump data-sheet COP A7/W35, A2/W35, A-7/W35, A-7/W55 | typical EN 14511 ranges | 4.95 / 4.20 / 3.30 / 2.38 |
| Seasonal COP, air-source heat pump in an existing house | Fraunhofer ISE field test: mean 3.4, range 2.6 – 4.9 | 3.50 |
| VDI 2067 price-dynamic factor | equals explicit year-by-year discounting | exact (tests) |
| BEG funding December 2026 | 30 % base + 16 % speed bonus on max. 28,000 € | 12,880 € |

## Data you keep up to date

All assumptions that change over time live in versioned YAML files, not in code:

| File | Content |
|---|---|
| `data/climate/freiburg.yaml` | DWD climate normals 1991-2020 |
| `data/economics/funding_beg.yaml` | BEG EM rates and the dated schedule (speed bonus and cost caps fall every 6 months) |
| `data/economics/legal_gmodg.yaml` | GModG bio-fuel quota for new gas/oil heating |
| `data/economics/prices.yaml` | Gas, electricity and CO₂ price scenarios, emission factors |
| `data/options/*.yaml` | Renovation options with costs and lifetimes |

## Run

```bash
pip install -e ".[dev]"
pytest -q                               # 90+ tests
python scripts/make_report.py           # regenerates reports/
uvicorn building_energy.api:app --reload  # API docs at http://127.0.0.1:8000/docs
```

Docker:

```bash
docker build -t building-energy-core .
docker run -p 8000:8000 building-energy-core
curl -X POST localhost:8000/v1/options/compare -H 'Content-Type: application/json' \
     -d '{"scenario": "high", "applicant": {"taxable_income_eur": 45000}}'
```

Library:

```python
from building_energy import load_building, load_climate, calculate_demand
from building_energy.options import compare_options, load_option_set
from building_energy.economics import load_prices

house, freiburg = load_building(), load_climate("freiburg")
print(calculate_demand(house, freiburg).summary())
for r in compare_options(house, freiburg, load_option_set(), load_prices().scenarios["medium"]):
    print(r.name, round(r.total_eur_per_year), "€/a", round(r.co2_t_per_year, 1), "t CO2/a")
```

## Limitations

* Single-zone monthly method; no hourly simulation, no room-by-room heating load (DIN EN 12831).
* Heat pump COP at monthly mean temperatures with a field-calibrated system factor.
* Costs and prices are illustrative planning values; replace them with offers and current tariffs.
* Educational project, not a certified calculation for energy certificates (GModG / DIN V 18599).

## Project structure

```
src/building_energy/
  building.py     Pydantic building model, YAML loader
  heat_loss.py    H_T, H_V, heat load
  climate.py      monthly climate data
  solar.py        irradiation on facades
  demand.py       monthly heating and cooling need
  generators.py   gas boiler, heat pump, hot water
  measures.py     renovation measures
  economics.py    VDI 2067, BEG funding, prices, GModG
  options.py      end-to-end option comparison
  api.py          FastAPI service
  data/           versioned YAML: climate, buildings, funding, law, prices, options
tests/            pytest, one file per step
scripts/          report generator
reports/          generated results and charts
```
