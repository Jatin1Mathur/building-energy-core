"""Example: an unrenovated single-family house from the 1970s.

U-values are typical for that construction period (uninsulated masonry,
old double glazing). Run with:  python examples/single_family_house_1970.py
"""

from building_energy import Building, Element, calculate_heat_loss, design_heat_load_w

house = Building(
    name="Single-family house, 1970s, unrenovated",
    heated_volume_m3=500,
    elements=[
        Element(name="external walls", type="wall", area_m2=150, u_value=1.4),
        Element(
            name="top-floor ceiling", type="roof", area_m2=100, u_value=0.8, temperature_factor=0.8
        ),
        Element(
            name="cellar ceiling", type="floor", area_m2=100, u_value=1.0, temperature_factor=0.6
        ),
        Element(
            name="windows", type="window", area_m2=30, u_value=2.8, orientation="S", g_value=0.75
        ),
    ],
)

if __name__ == "__main__":
    result = calculate_heat_loss(house)
    print(house.name)
    print(f"  Envelope area A           {house.envelope_area_m2:8.1f} m²")
    for name, h in result.transmission_by_element_w_per_k.items():
        share = h / result.transmission_w_per_k
        print(f"    {name:<22} {h:8.1f} W/K  ({share:5.1%})")
    print(f"  Transmission H_T          {result.transmission_w_per_k:8.1f} W/K")
    print(f"  Ventilation  H_V          {result.ventilation_w_per_k:8.1f} W/K")
    print(f"  Total        H            {result.total_w_per_k:8.1f} W/K")
    print(f"  Specific H'_T             {result.specific_transmission_w_per_m2k:8.2f} W/(m²·K)")
    # Example design temperature; look up the real value for a site in DIN/TS 12831-1.
    print(f"  Heat load at -12 °C       {design_heat_load_w(house, -12) / 1000:8.1f} kW")
