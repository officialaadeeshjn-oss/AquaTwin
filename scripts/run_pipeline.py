#!/usr/bin/env python3
"""
AquaTwin v2 Full Pipeline Runner
Runs the complete analysis pipeline for all stations.
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd

from backend.services.data_service import DataService
from backend.services.analysis_service import AnalysisService
from backend.services.forecast_service import ForecastService
from backend.models.health import HealthRiskService
from backend.geochem.speciation import GeochemService
from backend.quantum.binding import TreatmentService
from backend.models.anomaly import AnomalyService
from backend.models.wqi import WQIService
from backend.models.bloom import BloomRiskService
from backend.models.whatif import WhatIfService
from backend.reports.generator import ReportGenerator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def run_full_pipeline(
    station_ids: list = None,
    output_dir: str = "reports/output",
    generate_reports: bool = True,
):
    """Run complete AquaTwin pipeline for specified stations."""
    
    logger.info("=" * 60)
    logger.info("Starting AquaTwin v2 Full Pipeline")
    logger.info("=" * 60)
    
    # Initialize services
    data_service = DataService()
    forecast_service = ForecastService()
    health_service = HealthRiskService()
    geochem_service = GeochemService()
    treatment_service = TreatmentService()
    anomaly_service = AnomalyService()
    wqi_service = WQIService()
    bloom_service = BloomRiskService()
    whatif_service = WhatIfService(data_service.records_df)
    report_generator = ReportGenerator()
    
    # Get waterbodies to process
    if station_ids is None:
        waterbodies = data_service.get_waterbodies(limit=100)
        station_ids = [s.id for s in waterbodies.waterbodies]
    
    logger.info(f"Processing {len(station_ids)} stations: {station_ids}")
    
    results = {}
    
    for station_id in station_ids:
        logger.info(f"\n--- Processing {station_id} ---")
        
        try:
            station_result = {}
            
            # 1. Usability Verdict
            logger.info("  Computing usability verdict...")
            verdict = data_service.get_usability_verdict(station_id)
            station_result["verdict"] = verdict.model_dump()
            logger.info(f"    Verdict: {verdict.verdict.value} (confidence: {verdict.confidence.value})")
            
            # 2. Contaminant Report
            logger.info("  Generating contaminant report...")
            contaminants = data_service.get_contaminant_report(station_id)
            station_result["contaminants"] = contaminants
            
            # 3. Geochemical Analysis
            logger.info("  Running geochemical analysis...")
            geochem = geochem_service.analyze_waterbody(station_id, data_service.records_df)
            station_result["geochem"] = geochem
            
            # 4. Forecast
            logger.info("  Generating forecasts...")
            forecasts = forecast_service.forecast_waterbody(station_id, data_service.records_df)
            station_result["forecasts"] = [f.model_dump() for f in forecasts]
            
            # 5. Health Risk
            logger.info("  Assessing health risk...")
            health = health_service.assess_waterbody(station_id, data_service.records_df)
            station_result["health"] = health.model_dump()
            
            # 6. Anomaly Detection
            logger.info("  Detecting anomalies...")
            anomalies = anomaly_service.detect_waterbody_anomalies(station_id, data_service.records_df)
            station_result["anomalies"] = anomalies.model_dump()
            
            # 7. WQI
            logger.info("  Computing Water Quality Index...")
            wqi = wqi_service.compute_waterbody_wqi(station_id, data_service.records_df)
            station_result["wqi"] = wqi
            
            # 8. Bloom Risk
            logger.info("  Predicting bloom risk...")
            bloom = bloom_service.predict_bloom_risk(
                station_id, data_service.records_df, pd.DataFrame()
            )
            station_result["bloom"] = bloom.model_dump()
            
            # 9. Treatment Design (for worst contaminant)
            if contaminants.worst_contaminants:
                worst = contaminants.worst_contaminants[0]
                logger.info(f"  Designing treatment for {worst}...")
                records = data_service.get_records(station_id, worst)
                if records:
                    conc = records[-1].value
                    unit = records[-1].unit
                    treatment = treatment_service.design_treatment(station_id, worst, conc, unit)
                    station_result["treatment"] = treatment
            
            # 10. What-if Scenarios
            logger.info("  Running what-if scenarios...")
            whatif_scenarios = []
            for scenario_id in ["sewage_reduction_50", "wetland_buffer", "aeration"]:
                scenario = whatif_service.run_scenario(station_id, scenario_id, data_service.records_df)
                whatif_scenarios.append(scenario.model_dump())
            station_result["whatif_scenarios"] = whatif_scenarios
            
            results[station_id] = station_result
            
            # 11. Generate Report
            if generate_reports:
                logger.info("  Generating PDF report...")
                output_path = Path(output_dir) / f"aquatwin_report_{station_id}_{datetime.now().strftime('%Y%m%d')}.pdf"
                output_path.parent.mkdir(parents=True, exist_ok=True)
                
                report_generator.generate(
                    waterbody_id=station_id,
                    data_service=data_service,
                    output_path=str(output_path),
                    format="pdf",
                    include_forecast=True,
                    include_treatment=True,
                    include_health=True,
                    include_geochem=True,
                    include_anomalies=True,
                    include_bloom=True,
                    include_whatif=True,
                )
                logger.info(f"    Report saved: {output_path}")
            
            logger.info(f"  ✓ Completed {station_id}")
            
        except Exception as e:
            logger.error(f"  ✗ Failed {station_id}: {e}", exc_info=True)
            results[station_id] = {"error": str(e)}
    
    # Save summary
    summary_path = Path(output_dir) / f"pipeline_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    import json
    with open(summary_path, "w") as f:
        # Convert non-serializable objects
        serializable = {}
        for k, v in results.items():
            serializable[k] = _make_serializable(v)
        json.dump(serializable, f, indent=2, default=str)
    
    logger.info(f"\nPipeline complete! Summary saved to {summary_path}")
    logger.info("=" * 60)
    
    return results


def _make_serializable(obj):
    """Convert objects to JSON-serializable format."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    elif isinstance(obj, dict):
        return {k: _make_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [_make_serializable(v) for v in obj]
    elif isinstance(obj, (str, int, float, bool, type(None))):
        return obj
    elif hasattr(obj, "__dict__"):
        return _make_serializable(obj.__dict__)
    else:
        return str(obj)


def main():
    parser = argparse.ArgumentParser(description="Run AquaTwin pipeline")
    parser.add_argument("--stations", nargs="+", help="Station IDs to process")
    parser.add_argument("--output", default="reports/output", help="Output directory")
    parser.add_argument("--no-reports", action="store_true", help="Skip PDF report generation")
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose logging")
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    run_full_pipeline(
        station_ids=args.stations,
        output_dir=args.output,
        generate_reports=not args.no_reports,
    )


if __name__ == "__main__":
    main()