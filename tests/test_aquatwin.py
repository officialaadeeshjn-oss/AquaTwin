"""
Comprehensive unit tests for AquaTwin v2 core modules.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backend.config import settings
from backend.data.processors import DataProcessor
from backend.data.satellite import SatelliteProcessor, compute_spectral_indices
from backend.geochem.speciation import SpeciationCalculator
from backend.models.anomaly import AnomalyDetector, AnomalyService
from backend.models.bloom import BloomRiskService
from backend.models.forecast import ForecastService
from backend.models.health import HealthRiskCalculator, HealthRiskService
from backend.models.whatif import WhatIfService
from backend.models.wqi import WQIService, compute_ccme_wqi, compute_subindex, compute_wqi_arithmetic, get_wqi_category
from backend.quantum.binding import AdsorptionModeler, BindingCalculator, TreatmentService
from backend.reports.generator import ReportGenerator
from backend.schemas import UsabilityVerdict
from backend.services.analysis_service import AnalysisService
from backend.services.data_service import DataService


@pytest.fixture(scope="module")
def data_service() -> DataService:
    return DataService()


def test_data_service_loads_waterbodies_and_borewells(data_service: DataService):
    res = data_service.get_waterbodies(limit=50)
    assert res.total >= 13
    assert len(res.waterbodies) == len(res.stations)
    assert any(w.water_body_type.value == "borewell" for w in res.waterbodies)
    wb = data_service.get_waterbody("WB_JAKKASANDRA")
    assert wb is not None
    assert wb.name == "Jakkasandra Lake"
    assert wb.record_count > 0


def test_usability_verdict_and_contaminants(data_service: DataService):
    analysis = AnalysisService(data_service)
    verdict = analysis.get_usability_verdict("WB_JAKKASANDRA", years=7)
    assert verdict.verdict in list(UsabilityVerdict)
    assert verdict.parameters_checked > 0

    report = analysis.get_contaminant_report("WB_JAKKASANDRA", years=7)
    assert report.waterbody_id == "WB_JAKKASANDRA"
    assert isinstance(report.worst_contaminants, list)

    sources = analysis.get_source_hints("WB_JAKKASANDRA")
    assert sources.waterbody_id == "WB_JAKKASANDRA"
    assert len(sources.comparisons) > 0


def test_wqi_arithmetic_and_ccme(data_service: DataService):
    stds = settings.standards.drinking.model_dump()
    assert compute_subindex(7.5, "ph", stds) == pytest.approx(0.0, abs=1e-6)
    assert compute_subindex(9.5, "ph", stds) == 100.0

    clean_sample = {"ph": 7.4, "tds": 200.0, "turbidity": 0.4, "fluoride": 0.3, "nitrate": 10.0, "dissolved_oxygen": 7.0}
    wqi_val, sub = compute_wqi_arithmetic(clean_sample, stds)
    assert 0 <= wqi_val <= 35
    assert get_wqi_category(wqi_val) in ["Excellent", "Good"]

    ccme_val, details = compute_ccme_wqi(clean_sample, stds)
    assert 0 <= ccme_val <= 100
    assert details["n_failed_params"] == 0

    wqi_svc = WQIService()
    wb_wqi = wqi_svc.compute_waterbody_wqi("WB_JAKKASANDRA", data_service.records_df, "arithmetic")
    assert wb_wqi is not None
    assert "wqi" in wb_wqi
    assert wb_wqi["category"] in ["Excellent", "Good", "Poor", "Very Poor", "Unsuitable"]


def test_geochem_speciation():
    calc = SpeciationCalculator()
    res = calc._compute_simplified(
        {"fluoride": 1.2, "arsenic": 0.02, "iron": 0.5, "calcium": 45.0, "magnesium": 15.0, "alkalinity": 120.0},
        ph=7.8,
        pe=5.0,
        temperature=25.0,
    )
    assert "F" in res["speciation"]
    assert res["speciation"]["F"]["dominant_species"] == "F-"
    assert "As" in res["speciation"]
    assert "Calcite" in res["saturation_indices"]


def test_treatment_binding_and_langmuir():
    calc = BindingCalculator()
    ranked = calc.rank_adsorbents_for_contaminant("fluoride")
    assert len(ranked) == 4
    energies = [r["binding_energy_kjmol"] for r in ranked]
    assert energies == sorted(energies)

    modeler = AdsorptionModeler()
    langmuir = modeler.fit_langmuir(-85.0, "fluoride", "alumina")
    assert langmuir["qmax"] > 0
    assert langmuir["kl"] > 0

    dose = modeler.calculate_dose(2.0, 0.5, langmuir["qmax"], langmuir["kl"])
    assert dose > 0
    cost = modeler.estimate_cost(dose, "alumina", 1000)
    assert cost > 0

    svc = TreatmentService()
    design = svc.design_treatment("WB_JAKKASANDRA", "fluoride", 1.5, "mg/L")
    assert design["recommended"] in ["alumina", "iron_oxide", "biochar", "activated_carbon"]
    assert design["dose_mg_per_L"] > 0
    assert design["cost_per_1000L"] > 0


def test_health_risk_usepa(data_service: DataService):
    calc = HealthRiskCalculator()
    hq = calc.assess_parameter("arsenic", 0.02)
    assert hq.is_carcinogenic is True
    assert hq.hq_child > hq.hq_adult

    svc = HealthRiskService()
    assessment = svc.assess_waterbody("WB_JAKKASANDRA", data_service.records_df)
    assert assessment.waterbody_id == "WB_JAKKASANDRA"
    assert len(assessment.hazard_quotients) > 0
    assert assessment.cumulative_hq_child >= assessment.cumulative_hq_adult


def test_forecast_service(data_service: DataService):
    svc = ForecastService()
    results = svc.forecast_waterbody(
        "WB_JAKKASANDRA",
        data_service.records_df,
        parameters=["ph"],
        horizon_months=6,
        model_name="ensemble",
    )
    assert len(results) == 1
    fc = results[0]
    assert fc.parameter == "ph"
    assert len(fc.points) == 6
    assert fc.points[0].lower_95 <= fc.points[0].value <= fc.points[0].upper_95


def test_anomaly_detection(data_service: DataService):
    svc = AnomalyService()
    res = svc.detect_waterbody_anomalies("WB_JAKKASANDRA", data_service.records_df, parameters=["ph", "bod"])
    assert res.waterbody_id == "WB_JAKKASANDRA"
    assert res.total_anomalies >= 0

    # Synthetic spike check on detector
    dates = pd.date_range("2020-01-01", periods=60, freq="MS")
    vals = np.sin(np.linspace(0, 6 * np.pi, 60)) + 10.0
    vals[45] = 50.0  # Clear spike
    series = pd.Series(vals, index=dates)
    detector = AnomalyDetector()
    anomalies = detector.detect_all(series, "bod")
    assert len(anomalies) >= 1


def test_bloom_and_whatif(data_service: DataService):
    bloom_svc = BloomRiskService()
    bloom = bloom_svc.predict_bloom_risk("WB_JAKKASANDRA", data_service.records_df, pd.DataFrame())
    assert bloom.risk_level in ["low", "medium", "high"]
    assert 0.0 <= bloom.probability <= 1.0

    whatif_svc = WhatIfService(data_service.records_df)
    scenarios = whatif_svc.get_scenarios()
    assert len(scenarios) >= 7
    res = whatif_svc.run_scenario("WB_JAKKASANDRA", "sewage_reduction_50", data_service.records_df)
    assert res.projected_wqi is not None
    custom_res = whatif_svc.run_scenario(
        "WB_JAKKASANDRA", "custom", data_service.records_df, custom_multipliers={"bod": 0.2, "cod": 0.2}
    )
    assert custom_res.name == "Custom Scenario"


def test_satellite_and_processor():
    indices = compute_spectral_indices({
        "B3": np.array([0.12]),
        "B4": np.array([0.08]),
        "B5": np.array([0.10]),
        "B8": np.array([0.04]),
        "B11": np.array([0.02]),
    })
    assert "ndwi" in indices and "mndwi" in indices and "ndci" in indices and "turbidity" in indices

    sat = SatelliteProcessor()
    df = sat.get_time_series_for_waterbody("WB_JAKKASANDRA", 12.9083, 77.5925, years=1)
    assert not df.empty

    proc = DataProcessor()
    raw = pd.DataFrame([
        {"waterbody_id": "WB_1", "parameter": "arsenic", "value": 15.0, "unit": "ug/l", "timestamp": datetime.now() - timedelta(days=30)},
        {"waterbody_id": "WB_1", "parameter": "arsenic", "value": 20.0, "unit": "ug/l", "timestamp": datetime.now()},
    ])
    cleaned = proc.clean_records(raw)
    assert (cleaned["unit"] == "mg/L").all()
    assert cleaned["value"].iloc[0] == pytest.approx(0.015)


def test_report_generator_html_and_pdf(data_service: DataService, tmp_path: Path):
    rg = ReportGenerator()
    html = rg.generate_html_preview("WB_JAKKASANDRA", data_service)
    assert "Jakkasandra" in html
    assert "AquaTwin" in html

    pdf_path = tmp_path / "test_report.pdf"
    rg.generate(
        waterbody_id="WB_JAKKASANDRA",
        data_service=data_service,
        output_path=str(pdf_path),
        format="pdf",
        include_forecast=False,
    )
    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 1000
