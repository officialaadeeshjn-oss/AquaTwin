"""
Health risk assessment for AquaTwin v2.
Computes hazard quotients and cancer risks per USEPA methodology.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.config import settings
from backend.schemas import HazardQuotient, HealthRiskAssessment, ConfidenceLevel

logger = logging.getLogger(__name__)


class HealthRiskCalculator:
    """Calculate human health risks from water contaminants."""
    
    def __init__(self):
        self.adult = settings.health.adult
        self.child = settings.health.child
        self.rfd = settings.health.reference_doses
        self.csf = settings.health.cancer_slope_factors
    
    def calculate_chronic_daily_intake(
        self,
        concentration: float,  # mg/L
        population: str = "adult",
    ) -> float:
        """
        Calculate Chronic Daily Intake (CDI) in mg/kg-day.
        
        CDI = (C × IR × EF × ED) / (BW × AT)
        
        Where:
        C = concentration (mg/L)
        IR = ingestion rate (L/day)
        EF = exposure frequency (days/year)
        ED = exposure duration (years)
        BW = body weight (kg)
        AT = averaging time (days)
        """
        if population == "adult":
            params = self.adult
        else:
            params = self.child
        
        cdi = (concentration * params.water_intake * params.exposure_frequency * params.exposure_duration) / \
              (params.body_weight * params.averaging_time_noncancer)
        
        return cdi
    
    def calculate_hazard_quotient(
        self,
        concentration: float,
        parameter: str,
        population: str = "adult",
    ) -> float:
        """
        Calculate Hazard Quotient (HQ).
        
        HQ = CDI / RfD
        
        HQ < 1: Negligible risk
        HQ 1-10: Low risk
        HQ 10-100: Moderate risk
        HQ > 100: High risk
        """
        rfd = self.rfd.get(parameter.lower())
        if rfd is None or rfd <= 0:
            return 0.0
        
        cdi = self.calculate_chronic_daily_intake(concentration, population)
        hq = cdi / rfd
        
        return hq
    
    def calculate_cancer_risk(
        self,
        concentration: float,
        parameter: str,
        population: str = "adult",
    ) -> Optional[float]:
        """
        Calculate incremental lifetime cancer risk.
        
        Risk = CDI × CSF
        
        Where CDI uses cancer averaging time (70 years).
        """
        csf = self.csf.get(parameter.lower())
        if csf is None:
            return None
        
        if population == "adult":
            params = self.adult
        else:
            params = self.child
        
        # CDI for cancer uses lifetime averaging time
        cdi_cancer = (concentration * params.water_intake * params.exposure_frequency * params.exposure_duration) / \
                     (params.body_weight * params.averaging_time_cancer)
        
        risk = cdi_cancer * csf
        return risk
    
    def get_risk_level(self, hq: float) -> str:
        """Convert HQ to risk level category."""
        if hq < 0.1:
            return "negligible"
        elif hq < 1:
            return "low"
        elif hq < 10:
            return "moderate"
        else:
            return "high"
    
    def assess_parameter(
        self,
        parameter: str,
        concentration: float,
    ) -> HazardQuotient:
        """Assess health risk for a single parameter."""
        hq_adult = self.calculate_hazard_quotient(concentration, parameter, "adult")
        hq_child = self.calculate_hazard_quotient(concentration, parameter, "child")
        
        risk_level_adult = self.get_risk_level(hq_adult)
        risk_level_child = self.get_risk_level(hq_child)
        
        is_carcinogenic = parameter.lower() in self.csf
        cancer_risk_adult = None
        cancer_risk_child = None
        
        if is_carcinogenic:
            cancer_risk_adult = self.calculate_cancer_risk(concentration, parameter, "adult")
            cancer_risk_child = self.calculate_cancer_risk(concentration, parameter, "child")
        
        return HazardQuotient(
            parameter=parameter,
            concentration=concentration,
            hq_adult=round(hq_adult, 4),
            hq_child=round(hq_child, 4),
            risk_level_adult=risk_level_adult,
            risk_level_child=risk_level_child,
            is_carcinogenic=is_carcinogenic,
            cancer_risk_adult=round(cancer_risk_adult, 2) if cancer_risk_adult else None,
            cancer_risk_child=round(cancer_risk_child, 2) if cancer_risk_child else None,
        )


class HealthRiskService:
    """Health risk assessment service."""
    
    def __init__(self):
        self.calculator = HealthRiskCalculator()
    
    def assess_waterbody(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        timestamp: Optional[datetime] = None,
    ) -> HealthRiskAssessment:
        """Assess health risks for a waterbody at a given time."""
        if timestamp is None:
            timestamp = datetime.now()
        
        # Get latest values for each parameter
        waterbody_data = records_df[records_df["waterbody_id"] == waterbody_id].copy()
        
        if waterbody_data.empty:
            return HealthRiskAssessment(
                waterbody_id=waterbody_id,
                timestamp=timestamp,
                hazard_quotients=[],
                cumulative_hq_adult=0,
                cumulative_hq_child=0,
                overall_risk_adult="unknown",
                overall_risk_child="unknown",
                priority_contaminants=[],
                confidence=ConfidenceLevel.INSUFFICIENT,
                tier="insufficient",
            )
        
        # Latest value per parameter
        latest = waterbody_data.sort_values("timestamp").groupby("parameter").last()
        
        hazard_quotients = []
        priority_contaminants = []
        
        for param, row in latest.iterrows():
            concentration = row["value"]
            unit = row["unit"]
            
            # Convert to mg/L if needed
            if unit == "µg/L":
                concentration = concentration / 1000
            elif unit == "MPN/100ml":
                # Microbial - different assessment
                continue
            
            hq = self.calculator.assess_parameter(param, concentration)
            hazard_quotients.append(hq)
            
            # Priority if HQ > 0.1 for either population
            if hq.hq_adult > 0.1 or hq.hq_child > 0.1:
                priority_contaminants.append(param)
        
        # Cumulative HQ (hazard index)
        cum_hq_adult = sum(hq.hq_adult for hq in hazard_quotients)
        cum_hq_child = sum(hq.hq_child for hq in hazard_quotients)
        
        overall_adult = self.calculator.get_risk_level(cum_hq_adult)
        overall_child = self.calculator.get_risk_level(cum_hq_child)
        
        # Sort priority by max HQ
        priority_contaminants.sort(
            key=lambda p: max(
                next((hq.hq_adult for hq in hazard_quotients if hq.parameter == p), 0),
                next((hq.hq_child for hq in hazard_quotients if hq.parameter == p), 0)
            ),
            reverse=True
        )
        
        # Confidence
        n_params = len(hazard_quotients)
        if n_params >= 10:
            confidence = ConfidenceLevel.HIGH
        elif n_params >= 5:
            confidence = ConfidenceLevel.MEDIUM
        elif n_params >= 2:
            confidence = ConfidenceLevel.LOW
        else:
            confidence = ConfidenceLevel.INSUFFICIENT
        
        return HealthRiskAssessment(
            waterbody_id=waterbody_id,
            timestamp=timestamp,
            hazard_quotients=hazard_quotients,
            cumulative_hq_adult=round(cum_hq_adult, 4),
            cumulative_hq_child=round(cum_hq_child, 4),
            overall_risk_adult=overall_adult,
            overall_risk_child=overall_child,
            priority_contaminants=priority_contaminants,
            confidence=confidence,
            tier="measured",
        )
    
    def get_risk_summary(self, assessment: HealthRiskAssessment) -> Dict:
        """Get summary of health risk assessment."""
        if not assessment.hazard_quotients:
            return {"status": "No data"}
        
        high_risk_params = [
            hq.parameter for hq in assessment.hazard_quotients
            if hq.risk_level_adult in ["moderate", "high"] or hq.risk_level_child in ["moderate", "high"]
        ]
        
        carcinogenic_params = [
            hq.parameter for hq in assessment.hazard_quotients
            if hq.is_carcinogenic and (hq.cancer_risk_adult or 0) > 1e-6
        ]
        
        return {
            "cumulative_hq_adult": assessment.cumulative_hq_adult,
            "cumulative_hq_child": assessment.cumulative_hq_child,
            "overall_risk_adult": assessment.overall_risk_adult,
            "overall_risk_child": assessment.overall_risk_child,
            "high_risk_parameters": high_risk_params,
            "carcinogenic_parameters": carcinogenic_params,
            "priority_contaminants": assessment.priority_contaminants,
            "total_parameters_assessed": len(assessment.hazard_quotients),
            "confidence": assessment.confidence,
        }