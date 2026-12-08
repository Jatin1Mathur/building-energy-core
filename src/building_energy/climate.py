"""Monthly climate data: temperatures and solar irradiation, loaded from versioned YAML files."""

from functools import cache
from importlib import resources

import yaml
from pydantic import BaseModel, Field

DAYS_IN_MONTH = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
HOURS_IN_MONTH = tuple(d * 24 for d in DAYS_IN_MONTH)
MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class MonthlyClimate(BaseModel):
    """Monthly mean values for one site."""

    name: str
    latitude_deg: float = Field(ge=-66, le=66)
    longitude_deg: float = Field(ge=-180, le=180)
    reference_period: str
    source: str
    temperatures_c: list[float] = Field(min_length=12, max_length=12)
    global_horizontal_kwh_m2: list[float] = Field(min_length=12, max_length=12)
    design_temperature_c: float = Field(le=0)

    @property
    def annual_mean_temperature_c(self) -> float:
        weighted = sum(t * d for t, d in zip(self.temperatures_c, DAYS_IN_MONTH, strict=True))
        return weighted / 365


def available_climates() -> list[str]:
    """Names of the bundled climate files (without extension)."""
    folder = resources.files("building_energy") / "data" / "climate"
    return sorted(
        p.name.removesuffix(".yaml") for p in folder.iterdir() if p.name.endswith(".yaml")
    )


@cache
def load_climate(name: str = "freiburg") -> MonthlyClimate:
    """Load a bundled climate data set, e.g. ``load_climate("freiburg")``."""
    if name not in available_climates():
        raise KeyError(f"unknown climate '{name}', available: {available_climates()}")
    path = resources.files("building_energy") / "data" / "climate" / f"{name}.yaml"
    return MonthlyClimate.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
