"""
Report generator for AquaTwin v2.
Creates HTML and PDF reports using Jinja2 templates and WeasyPrint (optional).
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

# WeasyPrint is optional (requires GTK on Windows). Import deferred to runtime.
WEASYPRINT_AVAILABLE = False
try:
    import weasyprint
    WEASYPRINT_AVAILABLE = True
except (ImportError, OSError):
    pass

from backend.config import settings
from backend.services.data_service import DataService
from backend.services.analysis_service import AnalysisService
from backend.models.forecast import ForecastService
from backend.models.health import HealthRiskService
from backend.geochem.speciation import GeochemService
from backend.quantum.binding import TreatmentService
from backend.models.anomaly import AnomalyService
from backend.models.wqi import WQIService
from backend.models.bloom import BloomRiskService
from backend.models.whatif import WhatIfService

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generate comprehensive water quality reports."""
    
    def __init__(self):
        self.template_dir = Path("backend/reports/templates")
        self.template_dir.mkdir(parents=True, exist_ok=True)
        
        self.env = Environment(
            loader=FileSystemLoader(str(self.template_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )
        
        self._create_default_template()
    
    def _create_default_template(self):
        """Create default HTML template if not exists or empty."""
        template_path = self.template_dir / "report.html"
        if not template_path.exists() or template_path.stat().st_size == 0:
            template_content = self._get_default_template()
            template_path.write_text(template_content, encoding="utf-8")
    
    def _get_default_template(self) -> str:
        """Return default HTML report template."""
        return '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AquaTwin Report - {{ waterbody.name }}</title>
    <style>
        body { font-family: 'Segoe UI', Arial, sans-serif; margin: 0; padding: 20px; color: #333; line-height: 1.6; }
        .container { max-width: 900px; margin: 0 auto; }
        .header { text-align: center; border-bottom: 3px solid #2c5f8a; padding-bottom: 20px; margin-bottom: 30px; }
        .logo { font-size: 2.5em; font-weight: bold; color: #2c5f8a; margin-bottom: 10px; }
        .subtitle { color: #666; font-size: 1.2em; }
        .section { margin-bottom: 30px; page-break-inside: avoid; }
        .section h2 { color: #2c5f8a; border-bottom: 2px solid #e0e0e0; padding-bottom: 10px; }
        .verdict { display: inline-block; padding: 10px 20px; border-radius: 5px; font-weight: bold; font-size: 1.2em; }
        .verdict-drinking { background: #d4edda; color: #155724; }
        .verdict-bathing { background: #cce5ff; color: #004085; }
        .verdict-irrigation { background: #fff3cd; color: #856404; }
        .verdict-fishing { background: #e2e3e5; color: #383d41; }
        .verdict-not_usable { background: #f8d7da; color: #721c24; }
        .confidence { display: inline-block; padding: 5px 10px; border-radius: 3px; font-size: 0.9em; margin-left: 10px; }
        .confidence-high { background: #d4edda; color: #155724; }
        .confidence-medium { background: #fff3cd; color: #856404; }
        .confidence-low { background: #f8d7da; color: #721c24; }
        .confidence-insufficient { background: #e2e3e5; color: #383d41; }
        table { width: 100%; border-collapse: collapse; margin: 15px 0; font-size: 0.9em; }
        th, td { padding: 10px; text-align: left; border-bottom: 1px solid #e0e0e0; }
        th { background: #f5f5f5; font-weight: 600; }
        tr:hover { background: #f9f9f9; }
        .exceed { color: #dc3545; font-weight: bold; }
        .within { color: #28a745; }
        .chart-placeholder { background: #f0f0f0; height: 200px; display: flex; align-items: center; justify-content: center; color: #999; margin: 15px 0; border-radius: 5px; }
        .footer { text-align: center; margin-top: 40px; padding-top: 20px; border-top: 1px solid #e0e0e0; color: #999; font-size: 0.85em; }
        .disclaimer { background: #f8f9fa; padding: 15px; border-radius: 5px; border-left: 4px solid #ffc107; margin: 20px 0; }
        .key-finding { background: #e7f3ff; padding: 10px; margin: 10px 0; border-left: 4px solid #2c5f8a; }
        .treatment-card { border: 1px solid #e0e0e0; border-radius: 5px; padding: 15px; margin: 10px 0; }
        .treatment-recommended { border-color: #28a745; background: #f8fff8; }
        .badge { display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.7rem; font-weight: 600; margin-left: 8px; }
        .badge-measured { background: #28a745; color: white; }
        .badge-satellite_derived { background: #17a2b8; color: white; }
        .badge-interpolated { background: #ffc107; color: #333; }
        .badge-modelled { background: #6f42c1; color: white; }
        .badge-estimated { background: #fd7e14; color: white; }
        .risk-high { color: #dc3545; font-weight: bold; }
        .risk-medium { color: #fd7e14; font-weight: bold; }
        .risk-low { color: #28a745; }
        .risk-negligible { color: #28a745; }
        @media print { .no-print { display: none; } }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div class="logo">🌊 AquaTwin</div>
            <div class="subtitle">Digital Twin Water Quality Report</div>
            <div>{{ waterbody.name }} ({{ waterbody.id }})</div>
            <div>{{ waterbody.state }}, {{ waterbody.district }} | {{ waterbody.water_body_type.value|title }}</div>
            <div>Generated: {{ generated_at.strftime('%Y-%m-%d %H:%M') }}</div>
        </div>

        <div class="disclaimer">
            <strong>Disclaimer:</strong> This report is generated by AquaTwin for informational purposes only. 
            Predictions are estimates based on available data and models, not certified laboratory results. 
            Satellite data only detects color-related properties (turbidity, chlorophyll, dyes). 
            Invisible contaminants require ground monitoring. Use for screening, not regulatory decisions.
        </div>

        <!-- Usability Verdict -->
        <div class="section">
            <h2>🏷️ Usability Verdict</h2>
            <div class="verdict verdict-{{ verdict.verdict.value }}">{{ verdict.verdict.value|upper }}</div>
            <span class="confidence confidence-{{ verdict.confidence.value }}">Confidence: {{ verdict.confidence.value }}</span>
            <p><strong>Parameters checked:</strong> {{ verdict.parameters_checked }} | <strong>Exceeding limits:</strong> {{ verdict.parameters_exceeding }}</p>
            <p><strong>Plain language:</strong> {{ verdict.plain_language }}</p>
            {% if verdict.reasons %}
            <h4>Reasons for Exceedance:</h4>
            <ul class="reason-list">
            {% for reason in verdict.reasons %}
                <li>{{ reason }}</li>
            {% endfor %}
            </ul>
            {% endif %}
        </div>

        <!-- Contaminant Report -->
        <div class="section">
            <h2>📊 Contaminant Report ({{ contaminant_report.period_years }} years)</h2>
            {% if contaminant_report.parameters %}
            <table>
                <thead>
                    <tr>
                        <th>Parameter</th>
                        <th>Unit</th>
                        <th>Mean</th>
                        <th>Max</th>
                        <th>Limit</th>
                        <th>Exceedances</th>
                        <th>Rate</th>
                        <th>Status</th>
                        <th>Confidence</th>
                        <th>Tier</th>
                    </tr>
                </thead>
                <tbody>
                {% for param in contaminant_report.parameters %}
                    <tr>
                        <td>{{ param.parameter }}</td>
                        <td>{{ param.unit }}</td>
                        <td>{{ "%.2f"|format(param.mean) }}</td>
                        <td>{{ "%.2f"|format(param.max) }}</td>
                        <td>{{ param.limit if param.limit is not none else 'N/A' }}</td>
                        <td>{{ param.exceedance_count }}/{{ param.count }}</td>
                        <td class="exceed">{{ "%.1f"|format(param.exceedance_rate * 100) }}%</td>
                        <td class="{{ 'exceed' if param.status == 'exceeds_limit' else 'within' }}">{{ param.status }}</td>
                        <td>{{ "%.0f"|format(param.confidence * 100) }}%</td>
                        <td><span class="badge badge-{{ param.tier.value }}">{{ param.tier.value }}</span></td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            <p><strong>Worst contaminants:</strong> {{ contaminant_report.worst_contaminants|join(', ') }}</p>
            {% else %}
            <p class="success">No contaminant exceedances detected in the monitoring period.</p>
            {% endif %}
        </div>

        <!-- Geochemical Explanation -->
        {% if geochem %}
        <div class="section">
            <h2>🔬 Geochemical Explanation</h2>
            <p><strong>Method:</strong> {{ geochem.method if geochem.method is defined else 'PyEQL / Analytical' }} | <strong>pH:</strong> {{ "%.1f"|format(geochem.ph if geochem.ph is defined else (geochem.speciation[0].ph if geochem.speciation else 7.5)) }} | <strong>pe:</strong> {{ "%.1f"|format(geochem.pe if geochem.pe is defined else (geochem.speciation[0].pe if geochem.speciation else 4.0)) }} | <strong>Temp:</strong> {{ "%.1f"|format(geochem.temperature if geochem.temperature is defined else (geochem.speciation[0].temperature if geochem.speciation else 25.0)) }}°C</p>
            <span class="confidence confidence-{{ geochem.confidence.value if geochem.confidence.value is defined else geochem.confidence }}">Confidence: {{ geochem.confidence.value if geochem.confidence.value is defined else geochem.confidence }}</span>
            <span class="badge badge-{{ geochem.tier.value if geochem.tier.value is defined else geochem.tier }}">{{ geochem.tier.value if geochem.tier.value is defined else geochem.tier }}</span>
            
            <h3>Speciation</h3>
            <table>
                <thead><tr><th>Element</th><th>Dominant Species</th><th>Distribution</th></tr></thead>
                <tbody>
                {% for spec in geochem.speciation %}
                    <tr>
                        <td>{{ spec.parameter }}</td>
                        <td><strong>{{ spec.dominant_species }}</strong></td>
                        <td>{% for sp, frac in spec.species.items() %}{{ sp }}: {{ "%.0f"|format(frac * 100) }}% {% endfor %}</td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            
            <h3>Saturation Indices</h3>
            <table>
                <thead><tr><th>Mineral</th><th>SI</th><th>Status</th><th>log IAP</th><th>log Kt</th></tr></thead>
                <tbody>
                {% for si in geochem.saturation_indices %}
                    <tr>
                        <td>{{ si.mineral }}</td>
                        <td>{{ "%.2f"|format(si.saturation_index) }}</td>
                        <td>{{ si.status }}</td>
                        <td>{{ "%.2f"|format(si.log_iap) }}</td>
                        <td>{{ "%.2f"|format(si.log_kt) }}</td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            
            <h3>Key Findings</h3>
            {% for finding in geochem.key_findings %}
            <div class="key-finding">{{ finding }}</div>
            {% endfor %}
            
            <div class="geochem-effects">
                <h4>pH Effect</h4><p>{{ geochem.ph_effect }}</p>
                <h4>Redox Effect</h4><p>{{ geochem.redox_effect }}</p>
            </div>
        </div>
        {% endif %}

        <!-- Forecast -->
        {% if forecast_results %}
        <div class="section">
            <h2>🔮 Forecast ({{ forecast_results[0].horizon_months }} months)</h2>
            {% for fc in forecast_results %}
            <h3>{{ fc.parameter }} ({{ fc.unit }}) - Model: {{ fc.model_used }}</h3>
            <p>Confidence: <span class="confidence confidence-{{ fc.confidence.value }}">{{ fc.confidence.value }}</span></p>
            {% if fc.warning %}<p style="color: #dc3545;"><strong>Warning:</strong> {{ fc.warning }}</p>{% endif %}
            {% if fc.backtest_mae %}<p>Backtest MAE: {{ "%.3f"|format(fc.backtest_mae) }}, RMSE: {{ "%.3f"|format(fc.backtest_rmse) }}</p>{% endif %}
            
            <table>
                <thead><tr><th>Date</th><th>Predicted</th><th>Lower (95%)</th><th>Upper (95%)</th></tr></thead>
                <tbody>
                {% for point in fc.points[:12] %}
                    <tr>
                        <td>{{ point.timestamp.strftime('%Y-%m') }}</td>
                        <td>{{ "%.3f"|format(point.value) }}</td>
                        <td>{{ "%.3f"|format(point.lower_95) }}</td>
                        <td>{{ "%.3f"|format(point.upper_95) }}</td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            <div class="chart-placeholder">[Forecast Chart - {{ fc.parameter }}]</div>
            {% endfor %}
        </div>
        {% endif %}

        <!-- Treatment Design -->
        {% if treatment %}
        <div class="section">
            <h2>💧 Treatment Design</h2>
            <p><strong>Target:</strong> {{ treatment.target_contaminant }} | Initial: {{ "%.2f"|format(treatment.initial_concentration) }} mg/L | Target: {{ "%.2f"|format(treatment.target_concentration) }} mg/L</p>
            
            <h3>Adsorbent Ranking</h3>
            <table>
                <thead><tr><th>Rank</th><th>Adsorbent</th><th>Binding Energy (kJ/mol)</th><th>qmax (mg/g)</th><th>Dose (mg/L)</th><th>Cost/1000L (₹)</th></tr></thead>
                <tbody>
                {% for ads in treatment.ranked_adsorbents %}
                    <tr class="{{ 'treatment-recommended' if ads.adsorbent == treatment.recommended else '' }}">
                        <td>{{ loop.index }}{% if ads.adsorbent == treatment.recommended %} ✓{% endif %}</td>
                        <td><strong>{{ ads.adsorbent }}</strong></td>
                        <td>{{ "%.1f"|format(ads.binding_energy_kjmol) }}</td>
                        <td>{{ ads.qmax_mg_g }}</td>
                        <td>{{ ads.dose_mg_per_L }}</td>
                        <td>₹{{ "%.2f"|format(ads.cost_per_1000L_INR) }}</td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            
            <div class="treatment-card treatment-recommended">
                <h4>✅ Recommended: {{ treatment.recommended }}</h4>
                <p>Dose: {{ treatment.dose_mg_per_L }} mg/L | Estimated Cost: ₹{{ treatment.cost_per_1000L }}/1000L</p>
                <span class="confidence confidence-{{ treatment.confidence }}">Confidence: {{ treatment.confidence }}</span>
            </div>
            
            <h3>Limitations</h3>
            <ul>
            {% for lim in treatment.limitations %}
                <li>{{ lim }}</li>
            {% endfor %}
            </ul>
        </div>
        {% endif %}

        <!-- Health Risk -->
        {% if health %}
        <div class="section">
            <h2>⚕️ Health Risk Assessment</h2>
            <p><strong>Overall Risk (Adult):</strong> {{ health.overall_risk_adult|upper }} (HI: {{ "%.3f"|format(health.cumulative_hq_adult) }})</p>
            <p><strong>Overall Risk (Child):</strong> {{ health.overall_risk_child|upper }} (HI: {{ "%.3f"|format(health.cumulative_hq_child) }})</p>
            
            <table>
                <thead><tr><th>Parameter</th><th>Conc.</th><th>HQ Adult</th><th>HQ Child</th><th>Risk Adult</th><th>Risk Child</th><th>Carcinogenic</th></tr></thead>
                <tbody>
                {% for hq in health.hazard_quotients %}
                    <tr>
                        <td>{{ hq.parameter }}</td>
                        <td>{{ "%.3f"|format(hq.concentration) }}</td>
                        <td>{{ "%.3f"|format(hq.hq_adult) }}</td>
                        <td>{{ "%.3f"|format(hq.hq_child) }}</td>
                        <td class="risk-{{ hq.risk_level_adult }}">{{ hq.risk_level_adult }}</td>
                        <td class="risk-{{ hq.risk_level_child }}">{{ hq.risk_level_child }}</td>
                        <td>{{ 'Yes' if hq.is_carcinogenic else 'No' }}</td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            
            <p><strong>Priority Contaminants:</strong> {{ health.priority_contaminants|join(', ') }}</p>
        </div>
        {% endif %}

        <!-- Anomalies -->
        {% if anomalies %}
        <div class="section">
            <h2>🚨 Anomaly Alerts</h2>
            <p>Total anomalies detected: {{ anomalies.total_anomalies }} (Rate: {{ "%.1f"|format(anomalies.anomaly_rate * 100) }}%)</p>
            {% if anomalies.recent_anomalies %}
            <h3>Recent Anomalies (Last 6 months)</h3>
            <table>
                <thead><tr><th>Date</th><th>Parameter</th><th>Value</th><th>Expected Range</th><th>Method</th><th>Severity</th></tr></thead>
                <tbody>
                {% for anom in anomalies.recent_anomalies[:10] %}
                    <tr>
                        <td>{{ anom.timestamp.strftime('%Y-%m-%d') }}</td>
                        <td>{{ anom.parameter }}</td>
                        <td>{{ "%.3f"|format(anom.value) }}</td>
                        <td>{{ "%.2f"|format(anom.expected_range[0]) }} - {{ "%.2f"|format(anom.expected_range[1]) }}</td>
                        <td>{{ anom.method }}</td>
                        <td><span class="severity-{{ anom.severity }}">{{ anom.severity }}</span></td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
            {% endif %}
        </div>
        {% endif %}

        <!-- Bloom Risk -->
        {% if bloom %}
        <div class="section">
            <h2>🌿 Algal Bloom Risk</h2>
            <p><strong>Risk Level:</strong> <span class="risk-{{ bloom.risk_level }}">{{ bloom.risk_level|upper }}</span> (Probability: {{ "%.0f"|format(bloom.probability * 100) }}%)</p>
            <p><strong>Forecast:</strong> {{ bloom.forecast_days }} days ahead</p>
            <p><strong>Key Factors:</strong></p>
            <ul>
            {% for factor, value in bloom.factors.items() %}
                <li>{{ factor }}: {{ value }}</li>
            {% endfor %}
            </ul>
            <span class="confidence confidence-{{ bloom.confidence.value if bloom.confidence.value is defined else bloom.confidence }}">Confidence: {{ bloom.confidence.value if bloom.confidence.value is defined else bloom.confidence }}</span>
        </div>
        {% endif %}

        <!-- What-If Scenarios -->
        {% if whatif_scenarios %}
        <div class="section">
            <h2>🎯 What-If Scenarios</h2>
            {% for scenario in whatif_scenarios %}
            <div class="treatment-card">
                <h4>{{ scenario.name }}</h4>
                <p>{{ scenario.description }}</p>
                <p><strong>Projected WQI:</strong> {{ scenario.projected_wqi }} | <strong>Projected Verdict:</strong> {{ scenario.projected_verdict.value if scenario.projected_verdict and scenario.projected_verdict.value is defined else scenario.projected_verdict }}</p>
                <span class="confidence confidence-{{ scenario.confidence.value if scenario.confidence.value is defined else scenario.confidence }}">Confidence: {{ scenario.confidence.value if scenario.confidence.value is defined else scenario.confidence }}</span>
                <p style="font-size:0.85em;color:#666;">{{ scenario.note }}</p>
            </div>
            {% endfor %}
        </div>
        {% endif %}

        <!-- WQI Ranking -->
        {% if ranking %}
        <div class="section">
            <h2>🏆 WQI Ranking</h2>
            <table>
                <thead><tr><th>Rank</th><th>Waterbody</th><th>WQI</th><th>Category</th><th>Confidence</th></tr></thead>
                <tbody>
                {% for wqi in ranking %}
                    <tr>
                        <td>{{ loop.index }}</td>
                        <td>{{ wqi.waterbody_id }}</td>
                        <td>{{ wqi.wqi }}</td>
                        <td>{{ wqi.category }}</td>
                        <td><span class="confidence confidence-{{ wqi.confidence }}">{{ wqi.confidence }}</span></td>
                    </tr>
                {% endfor %}
                </tbody>
            </table>
        </div>
        {% endif %}

        <div class="footer">
            <p>AquaTwin Digital Twin Report | Generated {{ generated_at.strftime('%Y-%m-%d %H:%M:%S') }}</p>
            <p>Data sources: CPCB, KSPCB, India-WRIS, Water Quality Portal, Sentinel-2, Open-Meteo</p>
            <p>Models: SARIMA/XGBoost ensemble, xtb (GFN2-xTB), PyEQL, Isolation Forest</p>
        </div>
    </div>
</body>
</html>'''
    
    def generate_html_preview(
        self,
        waterbody_id: Optional[str] = None,
        data_service: Optional[DataService] = None,
        station_id: Optional[str] = None,
    ) -> str:
        """Generate HTML preview for a waterbody."""
        wb_id = waterbody_id or station_id
        if not wb_id or data_service is None:
            raise ValueError("waterbody_id and data_service are required")
        context = self._gather_report_data(wb_id, data_service)
        context["generated_at"] = datetime.now()
        
        template = self.env.get_template("report.html")
        return template.render(**context)
    
    def generate(
        self,
        waterbody_id: Optional[str] = None,
        data_service: Optional[DataService] = None,
        output_path: str = "reports/output/report.pdf",
        format: str = "pdf",
        include_forecast: bool = True,
        include_treatment: bool = True,
        include_health: bool = True,
        include_geochem: bool = True,
        include_anomalies: bool = True,
        include_bloom: bool = True,
        include_whatif: bool = True,
        station_id: Optional[str] = None,
    ) -> None:
        """Generate full report and save to file."""
        wb_id = waterbody_id or station_id
        if not wb_id or data_service is None:
            raise ValueError("waterbody_id and data_service are required")
        logger.info(f"Generating {format} report for {wb_id}...")
        
        context = self._gather_report_data(
            wb_id, data_service,
            include_forecast, include_treatment, include_health,
            include_geochem, include_anomalies, include_bloom, include_whatif
        )
        context["generated_at"] = datetime.now()
        
        template = self.env.get_template("report.html")
        html_content = template.render(**context)
        
        out_path = Path(output_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        
        if format == "html":
            out_path.write_text(html_content, encoding="utf-8")
        elif format == "pdf":
            if WEASYPRINT_AVAILABLE:
                try:
                    from weasyprint import HTML
                    HTML(string=html_content).write_pdf(str(out_path))
                except Exception as e:
                    logger.warning(f"WeasyPrint PDF failed ({e}), using matplotlib PDF fallback")
                    self._render_pdf_fallback(context, out_path)
            else:
                self._render_pdf_fallback(context, out_path)
        else:
            raise ValueError(f"Unknown format: {format}")
        
        logger.info(f"Report saved to {out_path}")

    def _render_pdf_fallback(self, context: Dict[str, Any], output_path: Path) -> None:
        """Pure-Python PDF fallback using Matplotlib PdfPages when WeasyPrint/GTK is unavailable."""
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_pdf import PdfPages

        wb = context["waterbody"]
        verdict = context["verdict"]
        contaminants = context["contaminant_report"]
        health = context.get("health")
        treatment = context.get("treatment")
        bloom = context.get("bloom")
        anomalies = context.get("anomalies")
        whatif = context.get("whatif_scenarios") or []

        with PdfPages(str(output_path)) as pdf:
            # Page 1: Executive Summary & Verdict
            fig = plt.figure(figsize=(8.27, 11.69))
            fig.patch.set_facecolor("white")
            lines = [
                f"AquaTwin v2 - Digital Twin Water Quality Report",
                f"Waterbody: {wb.name} ({wb.id})",
                f"Location: {wb.district}, {wb.state} | Type: {wb.water_body_type.value.title()}",
                f"Generated: {context['generated_at'].strftime('%Y-%m-%d %H:%M')}",
                "",
                f"USABILITY VERDICT: {verdict.verdict.value.upper()} (Confidence: {verdict.confidence.value})",
                f"Summary: {verdict.plain_language}",
                f"Parameters Checked: {verdict.parameters_checked} | Exceeding Limits: {verdict.parameters_exceeding}",
                "",
                "Key Exceedances:",
            ]
            for r in (verdict.reasons or ["None"])[:8]:
                lines.append(f"  - {r}")
            lines.append("")
            if contaminants and contaminants.worst_contaminants:
                lines.append("Worst Contaminants: " + ", ".join(contaminants.worst_contaminants))
            if health:
                lines.extend([
                    "",
                    f"HEALTH RISK (USEPA):",
                    f"  Adult Risk: {health.overall_risk_adult.upper()} (HI={health.cumulative_hq_adult:.3f})",
                    f"  Child Risk: {health.overall_risk_child.upper()} (HI={health.cumulative_hq_child:.3f})",
                    f"  Priority: {', '.join(health.priority_contaminants) or 'None'}",
                ])
            if treatment:
                lines.extend([
                    "",
                    f"TREATMENT DESIGN ({treatment['target_contaminant']}):",
                    f"  Initial: {treatment['initial_concentration']:.3f} -> Target: {treatment['target_concentration']:.3f} mg/L",
                    f"  Recommended Adsorbent: {treatment['recommended']}",
                    f"  Dose: {treatment['dose_mg_per_L']} mg/L | Est. Cost: INR {treatment['cost_per_1000L']}/1000L",
                ])
            if bloom:
                lines.extend([
                    "",
                    f"ALGAL BLOOM RISK ({bloom.forecast_days}d): {bloom.risk_level.upper()} ({bloom.probability*100:.0f}%)",
                ])
            if anomalies:
                lines.append(f"ANOMALIES DETECTED: {anomalies.total_anomalies} total, {len(anomalies.recent_anomalies)} recent")
            if whatif:
                lines.append("")
                lines.append("WHAT-IF SCENARIOS (Illustrative):")
                for s in whatif[:4]:
                    v_str = s.projected_verdict.value if hasattr(s.projected_verdict, "value") else s.projected_verdict
                    lines.append(f"  - {s.name}: Projected WQI={s.projected_wqi}, Verdict={v_str}")

            fig.text(0.08, 0.94, "\n".join(lines), va="top", ha="left", fontsize=9.5, family="monospace")
            pdf.savefig(fig)
            plt.close(fig)
    
    def _gather_report_data(
        self,
        waterbody_id: str,
        data_service: DataService,
        include_forecast: bool = True,
        include_treatment: bool = True,
        include_health: bool = True,
        include_geochem: bool = True,
        include_anomalies: bool = True,
        include_bloom: bool = True,
        include_whatif: bool = True,
    ) -> Dict[str, Any]:
        """Gather all data needed for report."""
        waterbody = data_service.get_waterbody(waterbody_id)
        
        # Usability verdict
        verdict = data_service.get_usability_verdict(waterbody_id)
        
        # Contaminant report
        contaminant_report = data_service.get_contaminant_report(waterbody_id)
        
        context = {
            "waterbody": waterbody,
            "verdict": verdict,
            "contaminant_report": contaminant_report,
        }
        
        # Geochemical analysis
        if include_geochem:
            try:
                geochem_service = GeochemService()
                geochem = geochem_service.analyze_waterbody(waterbody_id, data_service.records_df)
                context["geochem"] = geochem
            except Exception as e:
                logger.warning(f"Geochem analysis failed: {e}")
                context["geochem"] = None
        
        # Forecast
        if include_forecast:
            try:
                forecast_service = ForecastService()
                forecast_results = forecast_service.forecast_waterbody(
                    waterbody_id, data_service.records_df
                )
                context["forecast_results"] = forecast_results
            except Exception as e:
                logger.warning(f"Forecast failed: {e}")
                context["forecast_results"] = []
        
        # Treatment
        if include_treatment and contaminant_report and contaminant_report.worst_contaminants:
            try:
                treatment_service = TreatmentService()
                worst = contaminant_report.worst_contaminants[0]
                records = data_service.get_records(waterbody_id, worst)
                if records:
                    conc = records[-1].value
                    unit = records[-1].unit
                    treatment = treatment_service.design_treatment(
                        waterbody_id, worst, conc, unit
                    )
                    context["treatment"] = treatment
            except Exception as e:
                logger.warning(f"Treatment design failed: {e}")
                context["treatment"] = None
        
        # Health risk
        if include_health:
            try:
                health_service = HealthRiskService()
                health = health_service.assess_waterbody(waterbody_id, data_service.records_df)
                context["health"] = health
            except Exception as e:
                logger.warning(f"Health assessment failed: {e}")
                context["health"] = None
        
        # Anomalies
        if include_anomalies:
            try:
                anomaly_service = AnomalyService()
                anomalies = anomaly_service.detect_waterbody_anomalies(waterbody_id, data_service.records_df)
                context["anomalies"] = anomalies
            except Exception as e:
                logger.warning(f"Anomaly detection failed: {e}")
                context["anomalies"] = None
        
        # Bloom risk
        if include_bloom:
            try:
                bloom_service = BloomRiskService()
                bloom = bloom_service.predict_bloom_risk(
                    waterbody_id, data_service.records_df, pd.DataFrame()
                )
                context["bloom"] = bloom
            except Exception as e:
                logger.warning(f"Bloom prediction failed: {e}")
                context["bloom"] = None
        
        # What-if scenarios
        if include_whatif:
            try:
                whatif_service = WhatIfService(data_service.records_df)
                scenarios = []
                for scenario_id in ["sewage_reduction_50", "wetland_buffer", "aeration"]:
                    scenario = whatif_service.run_scenario(waterbody_id, scenario_id, data_service.records_df)
                    scenarios.append(scenario)
                context["whatif_scenarios"] = scenarios
            except Exception as e:
                logger.warning(f"What-if scenarios failed: {e}")
                context["whatif_scenarios"] = []
        
        # WQI Ranking
        try:
            wqi_service = WQIService()
            if data_service.waterbodies_gdf is not None:
                # Get waterbodies in same district
                wb = data_service.get_waterbody(waterbody_id)
                if wb:
                    rankings = wqi_service.rank_by_region(
                        data_service.records_df,
                        data_service.waterbodies_gdf,
                        "district",
                        wb.district,
                    )
                    context["ranking"] = rankings
        except Exception as e:
            logger.warning(f"Ranking failed: {e}")
            context["ranking"] = []
        
        return context


import pandas as pd