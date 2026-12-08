"""Step-6 tests: REST API."""

import pytest
from fastapi.testclient import TestClient

from building_energy import load_building
from building_energy.api import app


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_catalog_lists_bundled_data(client):
    body = client.get("/v1/catalog").json()
    assert "freiburg" in body["climates"]
    assert set(body["price_scenarios"]) == {"low", "medium", "high"}


def test_heat_loss_for_example(client):
    body = client.post("/v1/heat-loss", json={"example": "single_family_1970"}).json()
    assert body["total_w_per_k"] > body["transmission_w_per_k"] > 0


def test_demand_with_inline_building(client):
    building = load_building().model_dump(mode="json")
    body = client.post("/v1/demand", json={"building": building}).json()
    assert len(body["months"]) == 12
    assert 150 < body["heating_need_kwh_per_m2"] < 250


def test_invalid_building_returns_422(client):
    bad = {"building": {"name": "x", "heated_volume_m3": -5, "elements": []}}
    assert client.post("/v1/demand", json=bad).status_code == 422


def test_unknown_climate_returns_404(client):
    assert client.post("/v1/demand", json={"climate": "atlantis"}).status_code == 404


def test_funding_endpoint(client):
    body = client.get("/v1/funding/heating", params={"on": "2026-12-15"}).json()
    assert body["rate"] == pytest.approx(0.46)
    assert client.get("/v1/funding/heating", params={"on": "2019-01-01"}).status_code == 422


def test_compare_options(client):
    body = client.post("/v1/options/compare", json={"scenario": "high"}).json()
    assert len(body["results"]) == 5
    assert body["lowest_co2_option"].startswith("E")
    names = [r["name"] for r in body["results"]]
    assert body["cheapest_option"] in names


def test_openapi_schema_is_generated(client):
    assert "/v1/options/compare" in client.get("/openapi.json").json()["paths"]
