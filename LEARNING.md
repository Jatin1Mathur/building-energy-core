# Learning guide

Each step explains the physics, works the example by hand, and lists questions you should be
able to answer in an interview before moving on.

---

## Step 1: How a building loses heat

### 1.1 The U-value

The **U-value** (thermal transmittance) says how many watts flow through **1 m²** of a
building element when the temperature difference across it is **1 K**. Unit: W/(m²·K).

| Element | 1970s, uninsulated | Good renovation today |
|---|---|---|
| External wall | 1.2 – 1.6 | 0.20 – 0.24 |
| Roof / top-floor ceiling | 0.6 – 0.9 | 0.14 – 0.20 |
| Cellar ceiling | 0.8 – 1.2 | 0.25 – 0.30 |
| Window | 2.7 – 3.0 (old double glazing) | 0.9 – 1.3 (triple glazing) |

Lower U = better insulation. A U-value comes from the layers of the element:
U = 1 / (R_si + Σ d/λ + R_se), with layer thickness d, conductivity λ and surface
resistances R_si, R_se. We take U as an input for now.

### 1.2 Transmission loss H_T

Heat conducted through the envelope:

```
H_T = Σ (b_i · U_i · A_i) + ΔU_WB · A
```

* **b_i (temperature factor, F_x):** not every element faces cold outside air. A cellar ceiling
  faces an unheated cellar that is warmer than outside, so it loses less. Typical values
  (DIN V 4108-6): 1.0 outside air, 0.8 ceiling to unheated attic, 0.6 floor to unheated cellar.
* **ΔU_WB (thermal bridges):** corners, balcony slabs and window reveals lose more heat than
  the flat surface. Instead of modelling each one, a flat surcharge on the whole envelope area
  is used: 0.10 W/(m²·K) without proof, 0.05 with standard construction details.

### 1.3 Ventilation loss H_V

Warm indoor air leaves and cold air enters. Heating that air costs energy:

```
H_V = ρ·c_p · n · V
```

* **ρ·c_p = 0.34 Wh/(m³·K):** heat needed to warm 1 m³ of air by 1 K
  (1.2 kg/m³ · 1005 J/(kg·K) = 1206 J/(m³·K) = 0.335 Wh/(m³·K)).
* **n:** air change rate, how often the whole air volume is replaced per hour.
* **V = 0.76 · V_e:** net air volume. V_e is measured on outer dimensions, so walls and floors
  are inside it; 0.76 is the simplified factor for buildings up to three storeys.

### 1.4 Heat load

On the coldest design day the heating system must cover:

```
Φ = (H_T + H_V) · (θ_i − θ_e)
```

This is the simplified version. A full heating-load calculation (DIN EN 12831) works room by room
and adds a reheat allowance. We need H mainly for the **annual energy demand** in step 2, where
it is multiplied with temperature differences summed over each month.

### 1.5 Worked example (the test case)

1970s house, V_e = 500 m³, envelope A = 150 + 100 + 100 + 30 = **380 m²**.

| Element | b · U · A | H in W/K |
|---|---|---|
| Walls | 1.0 · 1.4 · 150 | 210 |
| Top-floor ceiling | 0.8 · 0.8 · 100 | 64 |
| Cellar ceiling | 0.6 · 1.0 · 100 | 60 |
| Windows | 1.0 · 2.8 · 30 | 84 |
| Thermal bridges | 0.10 · 380 | 38 |
| **H_T** | | **456** |

H_V = 0.34 · 0.6 · (0.76 · 500) = 0.34 · 0.6 · 380 = **77.52 W/K**

H = 456 + 77.52 = **533.52 W/K**

Heat load at −12 °C: 533.52 · (20 − (−12)) = 533.52 · 32 = **17 073 W ≈ 17.1 kW**

H'_T = 456 / 380 = **1.20 W/(m²·K)**. For comparison, a well-renovated house reaches about
0.4 – 0.5, a new building below 0.4.

### 1.6 Code decisions

| Decision | Why |
|---|---|
| Pydantic models for inputs | Wrong inputs (negative area, U = 0) fail at the boundary with a clear message; the maths stays clean |
| Pure functions for the maths | Easy to test with hand-calculated numbers; no hidden state |
| Units in every name (`_w_per_k`, `area_m2`) | Unit errors are the most common bug in engineering code |
| Constants with a derivation comment | A reviewer can check where 0.34 comes from |
| Per-element breakdown in the result | Shows which element to renovate first; this is what a user of the software needs |

### 1.7 Check yourself

1. What does U = 1.4 W/(m²·K) mean in one sentence?
2. Why is the cellar ceiling multiplied by 0.6?
3. Where do thermal bridges occur, and why use a flat surcharge?
4. Where does 0.34 Wh/(m³·K) come from?
5. Why is V smaller than V_e?
6. Replacing the windows (U 2.8 → 0.9) saves how many W/K? *(30 · 1.9 = 57 W/K)*
7. Which element would you renovate first in the example, and why?
8. Why is the simplified heat load not enough to size a real heat pump?

---

## Step 2: Monthly heating and cooling need

### 2.1 The monthly energy balance

For every month, losses and gains are compared:

```
Q_ht = H · (θ_set − θ_e) · t          losses (transmission + ventilation), kWh
Q_gn = Q_int + Q_sol                  gains, kWh
Q_H  = Q_ht − η_H,gn · Q_gn           heating need
Q_C  = Q_gn − η_C,ls · Q_ht,C         cooling need (with the cooling set-point, 26 °C)
```

* **t:** hours of the month (744 in January).
* **Q_int:** people, appliances, lighting: 5 W/m² of floor area for homes (DIN V 4108-6).
  January: 5 · 160 · 744 / 1000 = 595 kWh.
* **Q_sol:** sun through windows: irradiation on the facade · window area · g-value ·
  frame factor 0.7 · shading 0.9 · non-perpendicular incidence 0.9.

### 2.2 Why a utilisation factor?

Not every gain is useful. On a sunny April afternoon the house would overheat, so the extra
heat is vented and does not replace heating. The utilisation factor η says which share is useful:

```
γ = Q_gn / Q_ht                       gain/loss ratio
a = 1 + τ / 15 h                      τ = C_m / H, the building's time constant
η_H,gn = (1 − γ^a) / (1 − γ^(a+1))    (= a / (a+1) if γ = 1)
```

* In January γ is small (gains ≪ losses): η ≈ 0.98, almost every gain is used.
* In May γ ≈ 1: η ≈ 0.7.
* A **heavy** building (large C_m, large τ) stores heat and uses more of the gains.

Worked check (test): γ = 0.5, a = 2 → η = (1 − 0.25) / (1 − 0.125) = **0.857**.

Cooling is the mirror image: η_C,ls tells how much of the losses (cool nights, cool days) remove
the gains before a cooling system has to.

### 2.3 From horizontal to facade irradiation

Weather data gives irradiation on a horizontal surface; windows are vertical. `solar.py`:

1. Sun position for a representative day of each month (declination, hour angle).
2. **Clearness index** K_T = H / H_0: measured irradiation over extraterrestrial irradiation.
3. **Erbs correlation:** cloudy months (low K_T) have a high diffuse share.
4. Spread over the day, then **transpose** each step onto the facade:
   I_T = I_b · R_b + I_d · (1 + cos β)/2 + I · ρ_g · (1 − cos β)/2
   (beam with geometry factor R_b, diffuse from half the sky, reflection from the ground).

Result for Freiburg: south facade 899 kWh/(m²a), east/west 720, north 421, horizontal 1,171.
In winter a south window gets **more** sun than the roof (low sun), in summer much less.

### 2.4 Result

The unrenovated house needs **193 kWh/(m²a)** heating: typical for a 1970s house in Germany.
January alone is about 6,000 kWh; June to August is almost zero.

### 2.5 Check yourself

1. Why can't you simply subtract all gains from all losses?
2. What happens to η when γ is very small? Very large?
3. Why does a heavy masonry house use solar gains better than a timber-frame house?
4. Why is a monthly method enough for annual demand but not for sizing a cooling unit?
5. Why does a south window gain more in January than a horizontal skylight?
6. The model shows a small cooling need even in January. Is that a bug? *(No: a property of the
   monthly method with low γ; it is negligible and standard in the norm.)*

---

## Step 3: Heat generators

### 3.1 Gas boiler

Final energy = useful heat / seasonal efficiency. Old boiler 0.80, new condensing boiler 0.92.

### 3.2 Heat pump

A heat pump moves heat from cold outside air to warm heating water. The ideal (Carnot) COP is
T_sink / (T_sink − T_source) in kelvin. Real machines reach about 45 % of that:

```
COP = 0.45 · (θ_flow + 273.15) / (θ_flow − θ_e)
A7/W35:  0.45 · 308.15 / 28 = 4.95        (data sheets: about 4.5 – 5)
A-7/W55: 0.45 · 328.15 / 62 = 2.38        (data sheets: about 2.2 – 2.6)
```

**Heating curve:** the flow temperature is high only on cold days. It rises linearly from
20 °C (at 20 °C outside) to the design flow temperature (at −12 °C).

**System factor 0.75:** defrosting, on/off cycling, pumps and storage losses. Calibrated so the
unrenovated house with 55 °C radiators reaches a seasonal COP of **3.5**, matching the Fraunhofer
ISE field test of air-source heat pumps in existing houses (mean 3.4, range 2.6 – 4.9).

**Hot water** (12.5 kWh/m²a, DIN V 4701-10) is heated to 50 °C, so its COP is lower.

### 3.3 Check yourself

1. What does SCOP 3.5 mean in one sentence?
2. Why does insulating a house raise the heat pump's efficiency?
3. Why is the SCOP after full renovation (3.59) only slightly higher than before (3.50)
   although the flow temperature drops from 55 to 45 °C? *(Hot water at 50 °C becomes a bigger
   share of the smaller demand.)*
4. Why is a data-sheet COP higher than a measured seasonal COP?

---

## Step 4: Renovation measures

New U-value after adding insulation (resistances add in series):

```
U_new = 1 / (1/U_old + d/λ)
wall:  1 / (1/1.4 + 0.16/0.035) = 1 / (0.714 + 4.571) = 0.189 W/(m²K)
```

Design: each measure is a Pydantic model with `apply(variant)` and `investment_eur(variant)`.
`apply_measures()` runs any list of them in order. Adding a new technology (for example a
ventilation system with heat recovery) means writing one new class; nothing else changes.
The `kind` field lets YAML files describe measures (discriminated union).

Check yourself: why must `apply()` return a copy instead of changing the building?
*(Options are compared from the same starting point; mutation would leak one option into the next.)*

---

## Step 5: Economics

### 5.1 VDI 2067 annuity method

Options have different patterns: one costs a lot now and little later, another the opposite.
The annuity turns everything into one constant yearly amount over T = 20 years:

```
a = (q − 1) / (1 − q^−T)             q = 1.03  →  a = 0.0672
capital:  (I − funding − R / q^T) · a      R = residual value of long-lived parts
energy:   A_1 · a · b,   b = (1 − (r/q)^T) / (q − r)   for a price rising by r per year
```

Because the CO₂ price does not rise at a constant rate, the code discounts each year explicitly;
a test proves this equals A_1 · a · b when the rate is constant.

### 5.2 BEG funding (as of the July 2026 reform)

| Heat pump, owner-occupied | Value |
|---|---|
| Base rate | 30 %, falls to 15 % in Q1 2027 (plus 15 % bonus for EU-made units) |
| Climate speed bonus | 16 %, falls by 4 points every 6 months, ends August 2028 |
| Income bonus | 40 / 30 / 10 % up to 30 / 40 / 50 k€ taxable income |
| Maximum | 70 % (80 % for low incomes) |
| Eligible costs | 28,000 €, falling by 750 € every 6 months to 22,000 € |
| Envelope | 15 % (+5 % with iSFP) on max. 30,000 € (60,000 € with iSFP) |

December 2026 example: min(30,000; 28,000) · (0.30 + 0.16) = **12,880 €**.

### 5.3 GModG and CO₂ price

* The GModG replaced the GEG in July 2026. The 65 % renewable rule is gone; a **new** gas boiler
  must instead burn a rising bio-fuel share: 10 % from 2029, 15 % 2030, 30 % 2035, 60 % 2040.
  The model prices that share with a biomethane premium (no CO₂ price on it).
* CO₂ price: 55 – 65 €/t in 2026 and 2027, then EU ETS 2 from 2028; three scenarios.

### 5.4 Check yourself

1. Why compare annuities instead of just adding up investments?
2. Why does a 40-year facade insulation have a residual value after 20 years, but a heat pump not?
3. Why is the new gas boiler more expensive per year than keeping the old one?
4. How much funding would a family with 45,000 € income and a child get in December 2026?
   *(0.30 + 0.16 + 0.30 = 0.76 → capped at 0.70 · 28,000 = 19,600 €)*
5. Which input would you update first when the BEG guideline changes, and where?

---

## Step 6: API

The calculation core is a plain library; `api.py` is a thin FastAPI layer that validates JSON
with the same Pydantic models and returns typed responses. FastAPI generates the OpenAPI
documentation at `/docs` automatically. Invalid input (negative volume) gives HTTP 422 before any
calculation runs. Docker packages the service; CI builds the image and calls the API.

Check yourself: why keep the core free of FastAPI imports?
*(It can be used from a backend, a notebook or a batch job, and tested without HTTP.)*

---

## Step 7: Interview summary in five sentences

1. I built a Python calculation core that computes monthly heating and cooling demand with the
   ISO 52016-1 monthly method on DWD climate data for Freiburg.
2. It models gas boilers and heat pumps, with the heat pump calibrated to Fraunhofer ISE field data.
3. Renovation measures are composable components loaded from YAML.
4. Economics follow VDI 2067 with the current BEG funding schedule, CO₂ price scenarios and the
   new GModG bio-fuel quota, all in versioned data files.
5. It runs as a tested FastAPI service in Docker. For a 1970s house the heat pump alone is the
   cheapest option in all price scenarios, and full renovation gives the lowest CO₂.
