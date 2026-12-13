"""
Analysis Service - Core analysis for AquaTwin v2.
Usability verdict, contaminant report, geochemical explanation, WQI.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.config import settings
from backend.schemas import (
    UsabilityResult, ContaminantReport, GeochemExplanation, SpeciationResult,
    SaturationIndexResult, ParameterSummary, ParameterStatus, ConfidenceLevel,
    UsabilityVerdict, WQIResult, DataTier, SourceHintResult, UpstreamDownstreamComparison
)
from backend.geochem.speciation import SpeciationCalculator
from backend.services.data_service import DataService

logger = logging.getLogger(__name__)


class AnalysisService:
    """Main analysis service for AquaTwin v2."""
    
    def __init__(self, data_service: DataService = None):
        self.data_service = data_service
        self.calculator = SpeciationCalculator()
    
    def get_usability_verdict(self, waterbody_id: str, years: int = 7) -> UsabilityResult:
        """Compute usability verdict for a waterbody."""
        if self.data_service:
            return self.data_service.get_usability_verdict(waterbody_id, years)
        
        # Fallback
        return UsabilityResult(
            verdict=UsabilityVerdict.NOT_USABLE,
            confidence=ConfidenceLevel.INSUFFICIENT,
            reasons=["Data service not available"],
            parameters_checked=0,
            parameters_exceeding=0,
            details={},
            plain_language="Analysis service not fully initialized",
        )
    
    def get_contaminant_report(self, waterbody_id: str, years: int = 7) -> ContaminantReport:
        """Generate comprehensive contaminant report."""
        if self.data_service:
            return self.data_service.get_contaminant_report(waterbody_id, years)
        
        return ContaminantReport(
            waterbody_id=waterbody_id,
            period_years=years,
            parameters=[],
            worst_contaminants=[],
            seasonal_summary={},
            trend_summary={},
        )
    
    def get_geochemical_explanation(
        self,
        waterbody_id: str,
        latest_only: bool = True,
    ) -> GeochemExplanation:
        """Get geochemical explanation: speciation, saturation indices, pH/redox effects."""
        if not self.data_service:
            return GeochemExplanation(
                waterbody_id=waterbody_id,
                timestamp=datetime.now(),
                speciation=[],
                saturation_indices=[],
                ph_effect="Data service not available",
                redox_effect="Data service not available",
                key_findings=[],
                confidence=ConfidenceLevel.INSUFFICIENT,
                tier=DataTier.MODELLED,
            )
        
        # Get latest record for each parameter
        if latest_only:
            latest = self.data_service.records_df[
                self.data_service.records_df["waterbody_id"] == waterbody_id
            ].sort_values("timestamp").groupby("parameter").last()
        else:
            latest = self.data_service.records_df[
                self.data_service.records_df["waterbody_id"] == waterbody_id
            ].groupby("parameter")["value"].mean()
        
        if latest.empty:
            return GeochemExplanation(
                waterbody_id=waterbody_id,
                timestamp=datetime.now(),
                speciation=[],
                saturation_indices=[],
                ph_effect="No data available",
                redox_effect="No data available",
                key_findings=["No monitoring data available for geochemical analysis"],
                confidence=ConfidenceLevel.INSUFFICIENT,
                tier=DataTier.MODELLED,
            )
        
        concentrations = latest["value"].to_dict() if "value" in latest.columns else latest.to_dict()
        
        # Get pH from data or use default
        ph = concentrations.get("ph", settings.geochem.default_ph)
        pe = settings.geochem.default_pe
        temperature = settings.geochem.default_temperature
        
        # Compute speciation
        result = self.calculator.compute_speciation(concentrations, ph, pe, temperature)
        
        # Format for API
        speciation_list = []
        for elem, data in result["speciation"].items():
            speciation_list.append(SpeciationResult(
                parameter=elem,
                total_concentration=data["total_molality"] * self._get_molar_mass(elem) * 1000,
                unit="mg/L",
                species=data["species"],
                dominant_species=data["dominant_species"],
                ph=result["ph"],
                pe=result["pe"],
                temperature=result["temperature"],
                tier=DataTier.MODELLED,
            ))
        
        sat_indices_list = []
        for mineral, data in result["saturation_indices"].items():
            sat_indices_list.append(SaturationIndexResult(
                mineral=mineral,
                saturation_index=data["saturation_index"],
                status=data["status"],
                log_iap=data["log_iap"],
                log_kt=data["log_kt"],
            ))
        
        # Generate explanations
        key_findings = []
        for elem in result["speciation"].keys():
            key_findings.extend(
                self.calculator.explain_contaminant(elem, result["speciation"], 
                                                   result["saturation_indices"], ph, pe)
            )
        
        ph_effect = self._get_ph_effect(ph, result["speciation"])
        redox_effect = self._get_redox_effect(pe, result["speciation"])
        
        confidence = "high" if hasattr(self.calculator, 'PYEQL_AVAILABLE') and self.calculator.PYEQL_AVAILABLE else "medium"
        
        return GeochemExplanation(
            waterbody_id=waterbody_id,
            timestamp=datetime.now(),
            speciation=speciation_list,
            saturation_indices=sat_indices_list,
            ph_effect=ph_effect,
            redox_effect=redox_effect,
            key_findings=key_findings,
            confidence=confidence,
            tier=DataTier.MODELLED,
        )
    
    def _get_molar_mass(self, element: str) -> float:
        masses = {"F": 19, "As": 74.92, "Fe": 55.85, "Mn": 54.94, 
                  "Ca": 40.08, "Mg": 24.31, "N": 14, "S": 32, "Cl": 35.45}
        return masses.get(element, 50)
    
    def _get_ph_effect(self, ph: float, speciation: Dict) -> str:
        if ph < 6:
            return f"Low pH ({ph:.1f}): Increases metal solubility (Al, Fe, Mn), enhances F- as HF, reduces As adsorption."
        elif ph > 8.5:
            return f"High pH ({ph:.1f}): Increases As mobility (desorption), promotes CaCO3 scaling, may precipitate metals as hydroxides."
        else:
            return f"Neutral pH ({ph:.1f}): Near-optimal for most water uses; metal solubility moderate."
    
    def _get_redox_effect(self, pe: float, speciation: Dict) -> str:
        if pe < 0:
            return f"Strongly reducing (pe={pe:.1f}): Fe/Mn as soluble Fe2+/Mn2+, As as As(III), NO3- reduced to NH4+."
        elif pe < 4:
            return f"Moderately reducing (pe={pe:.1f}): Fe2+ dominant, As(III) significant, denitrification active."
        elif pe < 8:
            return f"Mildly oxidizing (pe={pe:.1f}): Transition zone; Fe/Mn oxides may form, As mixed III/V."
        else:
            return f"Oxidizing (pe={pe:.1f}): Fe/Mn as insoluble oxides, As as As(V), NO3- stable."
    
    def _compute_wqi(self, waterbody_id: str) -> Optional[Dict]:
        """Compute Water Quality Index for a waterbody."""
        if not self.data_service or self.data_service.records_df is None:
            return None
        
        # Get latest value for each parameter
        latest = self.data_service.records_df[
            self.data_service.records_df["waterbody_id"] == waterbody_id
        ].sort_values("timestamp").groupby("parameter").last()
        
        if latest.empty:
            return None
        
        param_values = latest["value"].to_dict()
        
        # Weighted arithmetic WQI
        weights = {
            "ph": 0.11, "tds": 0.10, "turbidity": 0.08, "fluoride": 0.10,
            "arsenic": 0.15, "nitrate": 0.10, "iron": 0.05, "manganese": 0.03,
            "total_hardness": 0.05, "chloride": 0.05, "sulfate": 0.04,
            "total_coliform": 0.10, "e_coli": 0.10, "lead": 0.05,
            "cadmium": 0.05, "chromium": 0.03, "mercury": 0.03,
            "ammonia": 0.03, "phosphate": 0.02, "dissolved_oxygen": 0.05,
            "bod": 0.04, "cod": 0.03,
        }
        
        standards = settings.standards.drinking.model_dump()
        
        subindices = {}
        weighted_sum = 0.0
        weight_sum = 0.0
        
        for param, value in param_values.items():
            if param in weights and param in standards:
                std = standards[param]
                if "max" in std and std["max"] is not None and std["max"] > 0:
                    subindex = min(100, (value / std["max"]) * 100) if value > 0 else 0
                elif "min" in std and std["min"] is not None and std["min"] > 0:
                    subindex = min(100, ((std["min"] - value) / std["min"]) * 100) if value < std["min"] else 0
                else:
                    subindex = 0
                
                subindices[param] = subindex
                weighted_sum += weights[param] * subindex
                weight_sum += weights[param]
        
        if weight_sum == 0:
            return None
        
        wqi = weighted_sum / weight_sum
        
        # Category
        if wqi <= 25:
            category = "Excellent"
        elif wqi <= 50:
            category = "Good"
        elif wqi <= 75:
            category = "Poor"
        elif wqi <= 100:
            category = "Very Poor"
        else:
            category = "Unsuitable"
        
        return {"wqi": round(wqi, 1), "category": category, "sub_indices": subindices}
    
    def get_wqi_ranking(
        self,
        waterbody_ids: List[str],
    ) -> List[WQIResult]:
        """Rank waterbodies by WQI."""
        results = []
        for wb_id in waterbody_ids:
            wqi_data = self._compute_wqi(wb_id)
            if wqi_data:
                results.append(WQIResult(
                    waterbody_id=wb_id,
                    wqi=wqi_data["wqi"],
                    category=wqi_data["category"],
                    sub_indices=wqi_data["sub_indices"],
                    parameters_used=list(wqi_data["sub_indices"].keys()),
                    confidence="medium",
                    tier=DataTier.MODELLED,
                ))
        
        results.sort(key=lambda x: x.wqi)
        return results

    def get_source_hints(self, waterbody_id: str) -> SourceHintResult:
        """Identify probable pollution sources via basin peer comparison and contaminant signatures."""
        if not self.data_service or self.data_service.waterbodies_gdf is None or self.data_service.records_df is None:
            return SourceHintResult(
                waterbody_id=waterbody_id,
                comparisons=[],
                suspected_entry_points=[],
                confidence=ConfidenceLevel.INSUFFICIENT,
            )

        gdf = self.data_service.waterbodies_gdf
        target_rows = gdf[gdf["id"] == waterbody_id]
        if target_rows.empty:
            return SourceHintResult(
                waterbody_id=waterbody_id,
                comparisons=[],
                suspected_entry_points=[],
                confidence=ConfidenceLevel.INSUFFICIENT,
            )

        target_wb = target_rows.iloc[0]
        basin = target_wb.get("basin")
        peers = gdf[(gdf["basin"] == basin) & (gdf["id"] != waterbody_id)] if basin else gdf[gdf["id"] != waterbody_id]
        peer_ids = peers["id"].tolist()

        target_df = self.data_service.records_df[self.data_service.records_df["waterbody_id"] == waterbody_id]
        peer_df = self.data_service.records_df[self.data_service.records_df["waterbody_id"].isin(peer_ids)]

        source_signatures = {
            "bod": ["Untreated domestic sewage", "Organic wastewater discharge"],
            "cod": ["Industrial effluent", "Untreated municipal wastewater"],
            "total_coliform": ["Sewage overflow / stormwater drain inflow", "Septic leakage"],
            "e_coli": ["Fecal sewage contamination", "Livestock / urban runoff"],
            "ammonia": ["Domestic sewage inflow", "Fertilizer / anaerobic sediment release"],
            "nitrate": ["Agricultural runoff", "Urban stormwater / septic leachate"],
            "phosphate": ["Detergent wastewater", "Agricultural fertilizer runoff"],
            "fluoride": ["Geogenic rock weathering", "Industrial discharge"],
            "arsenic": ["Geogenic aquifer/sediment mobilization", "Industrial leachate"],
            "turbidity": ["Stormwater silt runoff", "Bank erosion / algal suspended solids"],
        }

        comparisons: List[UpstreamDownstreamComparison] = []
        suspected_entry_points: List[Dict[str, Any]] = []
        key_params = ["bod", "cod", "ammonia", "nitrate", "phosphate", "total_coliform", "turbidity"]

        land_use = (
            {"urban": 0.65, "agriculture": 0.2, "industrial": 0.15}
            if target_wb.get("district") in ["Bengaluru Urban", "South Delhi", "Kanpur Nagar"]
            else {"urban": 0.3, "agriculture": 0.5, "industrial": 0.2}
        )

        for param in key_params:
            t_vals = target_df[target_df["parameter"] == param]["value"]
            if t_vals.empty:
                continue
            downstream_mean = float(t_vals.mean())
            p_vals = peer_df[peer_df["parameter"] == param]["value"] if not peer_df.empty else pd.Series(dtype=float)
            upstream_mean = float(p_vals.mean()) if not p_vals.empty else downstream_mean
            diff = downstream_mean - upstream_mean
            pct_change = (diff / upstream_mean * 100.0) if upstream_mean > 0 else 0.0
            likely = source_signatures.get(param, ["Mixed urban/diffuse runoff"])

            comparisons.append(UpstreamDownstreamComparison(
                waterbody_id=waterbody_id,
                upstream_ids=peer_ids[:3],
                downstream_ids=[waterbody_id],
                parameter=param,
                upstream_mean=round(upstream_mean, 3),
                downstream_mean=round(downstream_mean, 3),
                difference=round(diff, 3),
                percent_change=round(pct_change, 1),
                likely_sources=likely,
                land_use_summary=land_use,
            ))

            if diff > 0 or param in ["bod", "total_coliform", "ammonia"]:
                limit, _ = self.data_service._get_standard_limit(param)
                if limit is not None and downstream_mean > limit:
                    suspected_entry_points.append({
                        "parameter": param,
                        "mean_concentration": round(downstream_mean, 3),
                        "limit": limit,
                        "elevation_pct": round(pct_change, 1),
                        "probable_sources": likely,
                    })

        return SourceHintResult(
            waterbody_id=waterbody_id,
            comparisons=comparisons,
            suspected_entry_points=suspected_entry_points,
            confidence=ConfidenceLevel.MEDIUM if comparisons else ConfidenceLevel.LOW,
        )


# For direct use without DataService
def compute_wqi_standalone(param_values: Dict[str, float]) -> Dict:
    """Standalone WQI computation."""
    weights = {
        "ph": 0.11, "tds": 0.10, "turbidity": 0.08, "fluoride": 0.10,
        "arsenic": 0.15, "nitrate": 0.10, "iron": 0.05, "manganese": 0.03,
        "total_hardness": 0.05, "chloride": 0.05, "sulfate": 0.04,
        "total_coliform": 0.10, "e_coli": 0.10, "lead": 0.05,
        "cadmium": 0.05, "chromium": 0.03, "mercury": 0.03,
        "ammonia": 0.03, "phosphate": 0.02, "dissolved_oxygen": 0.05,
        "bod": 0.04, "cod": 0.03,
    }
    
    standards = settings.standards.drinking.model_dump()
    
    subindices = {}
    weighted_sum = 0.0
    weight_sum = 0.0
    
    for param, value in param_values.items():
        if param in weights and param in standards:
            std = standards[param]
            if "max" in std and std["max"] is not None:
                subindex = min(100, (value / std["max"]) * 100) if value > 0 else 0
            elif "min" in std and std["min"] is not None:
                subindex = min(100, ((std["min"] - value) / std["min"]) * 100) if value < std["min"] else 0
            else:
                subindex = 0
            
            subindices[param] = subindex
            weighted_sum += weights[param] * subindex
            weight_sum += weights[param]
    
    if weight_sum == 0:
        return {"wqi": 0, "category": "Unknown", "sub_indices": {}}
    
    wqi = weighted_sum / weight_sum
    
    if wqi <= 25:
        category = "Excellent"
    elif wqi <= 50:
        category = "Good"
    elif wqi <= 75:
        category = "Poor"
    elif wqi <= 100:
        category = "Very Poor"
    else:
        category = "Unsuitable"
    
    return {"wqi": round(wqi, 1), "category": category, "sub_indices": subindices}