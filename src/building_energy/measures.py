"""Renovation measures as composable components (step 4).

A *variant* is a building plus its heat generator. Every measure is a small Pydantic model
with two methods:

* ``apply(variant) -> variant``  returns a changed copy (never mutates the input)
* ``investment_eur(variant)``    what the measure costs for this building

Because measures share this interface, any combination can be applied in sequence, and a new
technology is added by writing one new class. Measures are loaded from YAML with a
discriminated union on the ``kind`` field.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from building_energy.building import Building, ElementType
from building_energy.generators import GasBoiler, HeatGenerator, HeatPump


class Variant(BaseModel):
    building: Building
    generator: HeatGenerator


class InsulateElements(BaseModel):
    """Add an insulation layer to all elements of one type.

    New U-value: thermal resistances add in series, U_new = 1 / (1/U_old + d/λ).
    """

    kind: Literal["insulate"] = "insulate"
    label: str
    element_type: ElementType
    thickness_m: float = Field(gt=0, le=0.5)
    conductivity_w_per_mk: float = Field(default=0.035, gt=0.01, le=0.2)
    cost_eur_per_m2: float = Field(ge=0)
    lifetime_years: int = Field(default=40, ge=1)
    funding_category: Literal["envelope"] = "envelope"

    def _targets(self, building: Building):
        if self.element_type == ElementType.WINDOW:
            raise ValueError("use ReplaceWindows for windows")
        return [e for e in building.elements if e.type == self.element_type]

    def apply(self, variant: Variant) -> Variant:
        building = variant.building.model_copy(deep=True)
        added_resistance = self.thickness_m / self.conductivity_w_per_mk
        building.elements = [
            e.model_copy(update={"u_value": 1 / (1 / e.u_value + added_resistance)})
            if e.type == self.element_type
            else e
            for e in building.elements
        ]
        return variant.model_copy(update={"building": building})

    def investment_eur(self, variant: Variant) -> float:
        return self.cost_eur_per_m2 * sum(e.area_m2 for e in self._targets(variant.building))

    def maintenance_eur_per_year(self, variant: Variant) -> float:
        return 0.0


class ReplaceWindows(BaseModel):
    """Replace all windows. New windows are also tighter, so the air change rate can drop."""

    kind: Literal["windows"] = "windows"
    label: str
    u_value: float = Field(gt=0.4, le=3)
    g_value: float = Field(gt=0.2, lt=0.9)
    air_change_rate_after: float | None = Field(default=None, ge=0.3, le=1.5)
    cost_eur_per_m2: float = Field(ge=0)
    lifetime_years: int = Field(default=30, ge=1)
    funding_category: Literal["envelope"] = "envelope"

    def apply(self, variant: Variant) -> Variant:
        building = variant.building.model_copy(deep=True)
        building.elements = [
            e.model_copy(update={"u_value": self.u_value, "g_value": self.g_value})
            if e.type == ElementType.WINDOW
            else e
            for e in building.elements
        ]
        if self.air_change_rate_after is not None:
            building.air_change_rate_per_h = min(
                building.air_change_rate_per_h, self.air_change_rate_after
            )
        return variant.model_copy(update={"building": building})

    def investment_eur(self, variant: Variant) -> float:
        windows = [e for e in variant.building.elements if e.type == ElementType.WINDOW]
        return self.cost_eur_per_m2 * sum(e.area_m2 for e in windows)

    def maintenance_eur_per_year(self, variant: Variant) -> float:
        return 0.0


class ReplaceHeating(BaseModel):
    """Install a new heat generator. Only heat pumps are eligible for BEG heating funding."""

    kind: Literal["heating"] = "heating"
    label: str
    generator: HeatGenerator
    investment_eur_total: float = Field(alias="investment_eur", ge=0)
    lifetime_years: int = Field(default=20, ge=1)
    maintenance_share_per_year: float = Field(default=0.025, ge=0, le=0.1)

    model_config = {"populate_by_name": True}

    @property
    def funding_category(self) -> Literal["heating"] | None:
        return "heating" if isinstance(self.generator, HeatPump) else None

    def apply(self, variant: Variant) -> Variant:
        generator = self.generator
        if isinstance(generator, GasBoiler):
            generator = generator.model_copy(update={"new_installation": True})
        return variant.model_copy(update={"generator": generator})

    def investment_eur(self, variant: Variant) -> float:
        return self.investment_eur_total

    def maintenance_eur_per_year(self, variant: Variant) -> float:
        return self.investment_eur_total * self.maintenance_share_per_year


Measure = Annotated[InsulateElements | ReplaceWindows | ReplaceHeating, Field(discriminator="kind")]


class AppliedMeasure(BaseModel):
    label: str
    category: str | None
    investment_eur: float
    lifetime_years: int
    maintenance_eur_per_year: float


def apply_measures(
    variant: Variant, measures: list[Measure]
) -> tuple[Variant, list[AppliedMeasure]]:
    """Apply measures in order; return the final variant and what each measure cost."""
    applied = []
    for measure in measures:
        applied.append(
            AppliedMeasure(
                label=measure.label,
                category=measure.funding_category,
                investment_eur=measure.investment_eur(variant),
                lifetime_years=measure.lifetime_years,
                maintenance_eur_per_year=measure.maintenance_eur_per_year(variant),
            )
        )
        variant = measure.apply(variant)
    return variant, applied
