"""Input model of a building: its envelope elements and ventilation.

All inputs are validated with Pydantic, so the calculation functions can
trust their inputs and stay free of defensive checks.
"""

from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class ElementType(StrEnum):
    """Kinds of envelope element. Used for reporting and, later, for renovation measures."""

    WALL = "wall"
    ROOF = "roof"  # roof or top-floor ceiling
    FLOOR = "floor"  # floor to ground or to an unheated cellar
    WINDOW = "window"
    DOOR = "door"


class Element(BaseModel):
    """One part of the thermal envelope, e.g. the external walls or all windows facing south.

    Attributes:
        name: Free label shown in reports.
        type: Kind of element.
        area_m2: Area in m² (for walls: without the window area).
        u_value: Thermal transmittance in W/(m²·K). Lower is better insulated.
        temperature_factor: Factor b (often called F_x) that reduces the loss when the element
            does not face outside air but an unheated space or the ground. 1.0 = outside air.
            Typical values (DIN V 4108-6): ceiling to unheated attic 0.8,
            floor to unheated cellar 0.6, floor on ground about 0.6.
        orientation: Compass orientation, needed later for solar gains on windows.
    """

    name: str
    type: ElementType
    area_m2: float = Field(gt=0)
    u_value: float = Field(gt=0, le=10, description="W/(m²·K)")
    temperature_factor: float = Field(default=1.0, gt=0, le=1)
    orientation: str | None = Field(default=None, pattern="^(N|NE|E|SE|S|SW|W|NW|horizontal)$")


class Building(BaseModel):
    """A heated building zone, modelled as a single zone.

    Attributes:
        name: Label for reports.
        elements: Envelope elements that separate the heated zone from outside or unheated space.
        heated_volume_m3: Gross heated volume V_e (outer dimensions), in m³.
        net_volume_factor: Net air volume / gross volume. 0.76 is the usual simplified value
            for buildings with up to three full storeys (used in German energy certificates).
        air_change_rate_per_h: Air change rate n in 1/h. 0.6 for a building with a passed
            airtightness test, about 0.7 without. Mechanical ventilation lowers the effective value.
        thermal_bridge_surcharge: Flat surcharge ΔU_WB in W/(m²·K) on the whole envelope
            area for thermal bridges. 0.10 without detailed proof, 0.05 with standard details.
        indoor_temperature_c: Set-point temperature for heating.
    """

    name: str
    elements: list[Element] = Field(min_length=1)
    heated_volume_m3: float = Field(gt=0)
    net_volume_factor: float = Field(default=0.76, gt=0, le=1)
    air_change_rate_per_h: float = Field(default=0.6, ge=0, le=5)
    thermal_bridge_surcharge: float = Field(default=0.10, ge=0, le=0.5)
    indoor_temperature_c: float = Field(default=20.0, ge=15, le=26)

    @model_validator(mode="after")
    def _unique_element_names(self) -> "Building":
        names = [e.name for e in self.elements]
        duplicates = {n for n in names if names.count(n) > 1}
        if duplicates:
            raise ValueError(f"element names must be unique, duplicated: {sorted(duplicates)}")
        return self

    @property
    def envelope_area_m2(self) -> float:
        """Total area A of the thermal envelope."""
        return sum(e.area_m2 for e in self.elements)

    @property
    def net_air_volume_m3(self) -> float:
        """Air volume V used for ventilation losses."""
        return self.heated_volume_m3 * self.net_volume_factor
