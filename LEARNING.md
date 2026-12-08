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
