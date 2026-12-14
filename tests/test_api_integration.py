"""
API Integration Tests for AquaTwin v2.
Tests all REST endpoints using FastAPI TestClient (or live BASE_URL if AQUATWIN_LIVE_URL is set).
"""
from __future__ import annotations

import json
import os

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.main import app


@pytest.fixture(scope="module")
def client():
    """HTTP client backed by live server when AQUATWIN_LIVE_URL is set, else FastAPI TestClient."""
    live_url = os.getenv("AQUATWIN_LIVE_URL")
    if live_url:
        with httpx.Client(base_url=live_url, timeout=60.0) as c:
            yield c
    else:
        with TestClient(app) as c:
            yield c


def _prefix() -> str:
    return "" if os.getenv("AQUATWIN_LIVE_URL") else "/api/v1"


def test_health_check(client):
    """Test health endpoint."""
    url = "/health" if not os.getenv("AQUATWIN_LIVE_URL") else "/../health"
    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "AquaTwin v2"


def test_list_stations(client):
    """Test listing waterbodies."""
    response = client.get(f"{_prefix()}/waterbodies?limit=10")
    assert response.status_code == 200
    data = response.json()
    assert "stations" in data
    assert "waterbodies" in data
    assert data["total"] >= 5
    assert len(data["stations"]) > 0

    station = data["stations"][0]
    for key in ["id", "name", "water_body_type", "latitude", "longitude"]:
        assert key in station


def test_get_station(client):
    """Test getting a specific station."""
    response = client.get(f"{_prefix()}/waterbodies/WB_JAKKASANDRA")
    assert response.status_code == 200
    station = response.json()
    assert station["id"] == "WB_JAKKASANDRA"
    assert station["name"] == "Jakkasandra Lake"
    assert station["water_body_type"] == "lake"


def test_get_station_not_found(client):
    """Test getting non-existent station."""
    response = client.get(f"{_prefix()}/waterbodies/NONEXISTENT")
    assert response.status_code == 404


def test_get_station_parameters(client):
    """Test getting station parameters."""
    response = client.get(f"{_prefix()}/waterbodies/WB_JAKKASANDRA/parameters")
    assert response.status_code == 200
    data = response.json()
    assert "parameters" in data
    assert len(data["parameters"]) > 0


def test_get_nearby_waterbodies(client):
    """Test finding nearby waterbodies."""
    response = client.get(f"{_prefix()}/waterbodies/nearby?lat=12.97&lng=77.59&max_distance_km=15")
    assert response.status_code == 200
    data = response.json()
    assert "waterbodies" in data
    assert len(data["waterbodies"]) > 0
    assert "distance_km" in data["waterbodies"][0]


def test_search_waterbodies(client):
    """Test search endpoint."""
    response = client.post(f"{_prefix()}/search", json={"query": "Jakkasandra", "limit": 5})
    assert response.status_code == 200
    data = response.json()
    assert "waterbodies" in data
    assert data["total"] > 0


def test_usability_verdict(client):
    """Test usability verdict endpoint."""
    response = client.get(f"{_prefix()}/analysis/WB_JAKKASANDRA/verdict?years=5")
    assert response.status_code == 200
    verdict = response.json()
    for key in ["verdict", "confidence", "parameters_checked", "parameters_exceeding", "details", "plain_language"]:
        assert key in verdict
    assert verdict["verdict"] in ["drinking", "bathing", "irrigation", "fishing", "not_usable"]


def test_contaminant_report(client):
    """Test contaminant report endpoint."""
    response = client.get(f"{_prefix()}/analysis/WB_JAKKASANDRA/contaminants?years=5")
    assert response.status_code == 200
    report = response.json()
    for key in ["waterbody_id", "period_years", "parameters", "worst_contaminants", "seasonal_summary"]:
        assert key in report


def test_geochemical_explanation(client):
    """Test geochemical explanation endpoint."""
    response = client.get(f"{_prefix()}/analysis/WB_JAKKASANDRA/geochem?latest_only=true")
    assert response.status_code == 200
    geochem = response.json()
    for key in ["waterbody_id", "speciation", "saturation_indices", "ph_effect", "redox_effect", "key_findings", "confidence"]:
        assert key in geochem


def test_anomalies_and_sources(client):
    """Test anomaly detection and pollution source endpoints."""
    anom_resp = client.get(f"{_prefix()}/analysis/WB_JAKKASANDRA/anomalies")
    assert anom_resp.status_code == 200
    anom = anom_resp.json()
    assert "total_anomalies" in anom
    assert "anomalies" in anom

    src_resp = client.get(f"{_prefix()}/analysis/WB_JAKKASANDRA/sources")
    assert src_resp.status_code == 200
    src = src_resp.json()
    assert src["waterbody_id"] == "WB_JAKKASANDRA"
    assert "comparisons" in src


def test_forecast(client):
    """Test forecast endpoint."""
    response = client.get(f"{_prefix()}/forecast/WB_JAKKASANDRA?parameters=ph,bod&horizon_months=6&model=ensemble")
    assert response.status_code == 200
    forecasts = response.json()
    assert isinstance(forecasts, list)
    assert len(forecasts) > 0

    forecast = forecasts[0]
    for key in ["waterbody_id", "parameter", "unit", "horizon_months", "points", "model_used", "confidence"]:
        assert key in forecast
    assert len(forecast["points"]) == 6
    point = forecast["points"][0]
    for key in ["timestamp", "value", "lower_95", "upper_95"]:
        assert key in point


def test_forecast_validation(client):
    """Test forecast validation endpoint."""
    response = client.get(f"{_prefix()}/forecast/WB_JAKKASANDRA/validation?parameter=ph&test_years=1")
    assert response.status_code == 200
    validation = response.json()
    assert validation["waterbody_id"] == "WB_JAKKASANDRA"
    assert validation["parameter"] == "ph"
    assert "validation_results" in validation


def test_treatment_design(client):
    """Test treatment design endpoint."""
    response = client.get(f"{_prefix()}/treatment/WB_JAKKASANDRA/design?contaminant=fluoride")
    assert response.status_code == 200
    treatment = response.json()
    for key in [
        "waterbody_id", "target_contaminant", "initial_concentration", "target_concentration",
        "ranked_adsorbents", "recommended", "dose_mg_per_L", "cost_per_1000L", "confidence",
    ]:
        assert key in treatment
    assert len(treatment["ranked_adsorbents"]) == 4


def test_adsorbent_ranking(client):
    """Test adsorbent ranking endpoint."""
    response = client.get(f"{_prefix()}/treatment/WB_JAKKASANDRA/adsorbents/ranking?contaminant=arsenate")
    assert response.status_code == 200
    ranking = response.json()
    assert len(ranking["ranking"]) == 4
    energies = [r["binding_energy_kjmol"] for r in ranking["ranking"]]
    assert energies == sorted(energies)


def test_treatment_cost(client):
    """Test treatment cost estimation."""
    response = client.get(f"{_prefix()}/treatment/WB_JAKKASANDRA/cost-estimate?contaminant=fluoride&volume_liters=5000")
    assert response.status_code == 200
    cost = response.json()
    for key in ["waterbody_id", "contaminant", "volume_liters", "recommended_adsorbent", "dose_mg_per_L", "total_adsorbent_kg", "estimated_cost_INR"]:
        assert key in cost


def test_health_risk(client):
    """Test health risk assessment endpoint."""
    response = client.get(f"{_prefix()}/health/WB_JAKKASANDRA")
    assert response.status_code == 200
    health = response.json()
    for key in [
        "waterbody_id", "hazard_quotients", "cumulative_hq_adult", "cumulative_hq_child",
        "overall_risk_adult", "overall_risk_child", "priority_contaminants", "confidence",
    ]:
        assert key in health


def test_bloom_risk(client):
    """Test bloom risk prediction endpoint."""
    response = client.get(f"{_prefix()}/bloom/WB_JAKKASANDRA?forecast_days=14")
    assert response.status_code == 200
    bloom = response.json()
    assert bloom["risk_level"] in ["low", "medium", "high"]
    assert 0 <= bloom["probability"] <= 1


def test_whatif_scenarios(client):
    """Test what-if scenarios endpoint."""
    response = client.get(f"{_prefix()}/whatif/scenarios")
    assert response.status_code == 200
    scenarios = response.json()
    assert len(scenarios) > 0

    response = client.get(f"{_prefix()}/whatif/WB_JAKKASANDRA?scenario_id=sewage_reduction_50")
    assert response.status_code == 200
    scenario = response.json()
    assert scenario["projected_wqi"] is not None

    custom = {"bod": 0.3, "cod": 0.3}
    response = client.get(
        f"{_prefix()}/whatif/WB_JAKKASANDRA?scenario_id=custom&custom_multipliers={json.dumps(custom)}"
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Custom Scenario"


def test_report_generation_and_preview(client):
    """Test report generation and preview endpoints."""
    request_data = {
        "station_id": "WB_JAKKASANDRA",
        "include_forecast": False,
        "include_treatment": True,
        "include_health": True,
        "include_geochem": True,
        "include_anomalies": True,
        "include_bloom": True,
        "include_whatif": True,
        "format": "pdf",
    }
    response = client.post(f"{_prefix()}/reports/generate", json=request_data)
    assert response.status_code == 200
    result = response.json()
    assert "report_id" in result
    assert "download_url" in result

    preview = client.get(f"{_prefix()}/reports/WB_JAKKASANDRA/preview?format=html")
    assert preview.status_code == 200
    assert "text/html" in preview.headers.get("content-type", "")
    assert "AquaTwin" in preview.text
    assert "Jakkasandra" in preview.text


def test_wqi_ranking(client):
    """Test WQI ranking endpoints."""
    response = client.get(f"{_prefix()}/analysis/ranking/district/Karnataka/Bengaluru%20Urban")
    assert response.status_code == 200
    ranking = response.json()
    assert len(ranking["rankings"]) >= 5

    response = client.get(f"{_prefix()}/analysis/ranking/station/WB_JAKKASANDRA/wqi")
    assert response.status_code == 200
    wqi = response.json()
    assert wqi["waterbody_id"] == "WB_JAKKASANDRA"
    assert "wqi" in wqi
    assert "category" in wqi
    assert "sub_indices" in wqi


def test_pin_report_and_borewell_references(client, monkeypatch):
    """Test pin-drop 5-year report referencing all water bodies and borewells."""
    monkeypatch.setenv("AQUATWIN_OFFLINE", "1")
    resp = client.get(f"{_prefix()}/analysis/pin-report?lat=12.9250&lng=77.6200&years=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["years"] == 5
    assert data["reference_summary"]["total_corpus_stations"] >= 50
    assert data["reference_summary"]["borewells_count"] >= 9
    assert any(r["water_body_type"] == "borewell" for r in data["reference_waterbodies"])

    dir_resp = client.get(f"{_prefix()}/analysis/wqi-directory?lat=12.9716&lng=77.5946&search=Bengaluru&include_internet=false")
    assert dir_resp.status_code == 200
    dir_data = dir_resp.json()
    assert dir_data["total"] >= 20

    preview = client.get(f"{_prefix()}/reports/pin/preview?lat=12.9250&lng=77.6200&years=5")
    assert preview.status_code == 200
    assert "5-Year Pin Report" in preview.text

    dl = client.get(f"{_prefix()}/reports/pin/download?lat=12.9250&lng=77.6200&years=5")
    assert dl.status_code == 200
    assert dl.headers.get("content-type", "").startswith("application/pdf")
    assert len(dl.content) > 1000

    assert len(data["verdict"]["details"]) >= 18
    std_resp = client.get(f"{_prefix()}/analysis/standards")
    assert std_resp.status_code == 200
    stds = std_resp.json()
    for cat in ("drinking", "bathing", "irrigation", "fishing"):
        assert cat in stds
