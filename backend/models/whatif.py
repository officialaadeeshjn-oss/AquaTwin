"""
What-if scenario simulator for AquaTwin v2.
Simple rule-based projected effects of interventions, labelled "illustrative".
"""
from __future__ import annotations

import logging
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from backend.config import settings
from backend.schemas import WhatIfScenario, ConfidenceLevel, UsabilityVerdict
from backend.models.wqi import compute_wqi_arithmetic

logger = logging.getLogger(__name__)


class WhatIfSimulator:
    """Simple rule-based what-if scenario simulator."""
    
    # Predefined scenarios with parameter multipliers
    SCENARIOS = {
        "sewage_reduction_50": {
            "name": "50% Sewage Inflow Reduction",
            "description": "Reduce sewage inflow by 50% (e.g., new STP, diversion)",
            "parameters": {
                "bod": 0.5,
                "cod": 0.5,
                "ammonia": 0.5,
                "total_coliform": 0.3,
                "e_coli": 0.3,
                "phosphate": 0.6,
                "nitrate": 0.8,
            },
        },
        "sewage_reduction_80": {
            "name": "80% Sewage Inflow Reduction",
            "description": "Reduce sewage inflow by 80% (comprehensive sewage management)",
            "parameters": {
                "bod": 0.2,
                "cod": 0.2,
                "ammonia": 0.2,
                "total_coliform": 0.1,
                "e_coli": 0.1,
                "phosphate": 0.3,
                "nitrate": 0.6,
            },
        },
        "wetland_buffer": {
            "name": "Constructed Wetland Buffer",
            "description": "Add constructed wetland as buffer zone (20-30% removal for most pollutants)",
            "parameters": {
                "bod": 0.7,
                "cod": 0.7,
                "ammonia": 0.6,
                "nitrate": 0.5,
                "phosphate": 0.4,
                "total_coliform": 0.5,
                "e_coli": 0.5,
                "tss": 0.6,
            },
        },
        "aeration": {
            "name": "Lake Aeration System",
            "description": "Install aeration system to increase dissolved oxygen",
            "parameters": {
                "dissolved_oxygen": 1.5,  # Increase
                "bod": 0.8,
                "ammonia": 0.7,
                "iron": 0.5,
                "manganese": 0.5,
            },
        },
        "alum_treatment": {
            "name": "Alum Treatment (Phosphorus Binding)",
            "description": "Add alum to precipitate phosphorus",
            "parameters": {
                "phosphate": 0.1,
                "turbidity": 0.3,
                "total_coliform": 0.7,
            },
        },
        "fish_stocking": {
            "name": "Biomanipulation (Fish Stocking)",
            "description": "Stock herbivorous fish to control algae",
            "parameters": {
                "chlorophyll_a": 0.5,
                "turbidity": 0.7,
                "phosphate": 0.8,
            },
        },
        "buffer_strips": {
            "name": "Vegetated Buffer Strips",
            "description": "Plant vegetated buffer strips around lake (30-50% removal)",
            "parameters": {
                "nitrate": 0.5,
                "phosphate": 0.4,
                "tss": 0.5,
                "bod": 0.7,
            },
        },
        "desilting": {
            "name": "Lake Desilting",
            "description": "Remove accumulated sediment (reduces internal loading)",
            "parameters": {
                "phosphate": 0.4,
                "ammonia": 0.6,
                "bod": 0.7,
                "turbidity": 0.5,
            },
        },
    }
    
    def __init__(self, records_df: pd.DataFrame):
        self.records_df = records_df
    
    def get_available_scenarios(self) -> List[Dict]:
        """Get list of available predefined scenarios."""
        return [
            {
                "id": k,
                "name": v["name"],
                "description": v["description"],
                "affected_parameters": list(v["parameters"].keys()),
            }
            for k, v in self.SCENARIOS.items()
        ]
    
    def run_scenario(
        self,
        waterbody_id: str,
        scenario_id: str,
        custom_multipliers: Optional[Dict[str, float]] = None,
    ) -> WhatIfScenario:
        """Run a what-if scenario for a waterbody."""
        # Get latest parameter values
        latest = self._get_latest_params(waterbody_id)
        
        if not latest:
            return WhatIfScenario(
                name="No Data",
                description="No monitoring data available for this waterbody",
                parameters={},
                confidence="insufficient",
                note="Illustrative only - requires monitoring data",
            )
        
        # Get scenario
        if scenario_id == "custom" and custom_multipliers:
            multipliers = custom_multipliers
            scenario_name = "Custom Scenario"
            scenario_desc = "User-defined parameter changes"
        elif scenario_id in self.SCENARIOS:
            scenario = self.SCENARIOS[scenario_id]
            multipliers = scenario["parameters"]
            scenario_name = scenario["name"]
            scenario_desc = scenario["description"]
        else:
            raise ValueError(f"Unknown scenario: {scenario_id}")
        
        # Apply multipliers
        projected = {}
        for param, value in latest.items():
            if param in multipliers:
                if multipliers[param] > 1:
                    # For parameters that increase (like DO)
                    projected[param] = value * multipliers[param]
                else:
                    projected[param] = value * multipliers[param]
            else:
                projected[param] = value
        
        # Compute WQI for current and projected
        standards = settings.standards.drinking.model_dump()
        current_wqi_val, _ = compute_wqi_arithmetic(latest, standards)
        projected_wqi_val, _ = compute_wqi_arithmetic(projected, standards)
        
        # Determine verdict
        projected_verdict = self._wqi_to_verdict(projected_wqi_val)
        
        return WhatIfScenario(
            name=scenario_name if scenario_id != "custom" else "Custom Scenario",
            description=scenario_desc if scenario_id != "custom" else "User-defined parameter changes",
            parameters={k: round(v, 3) for k, v in projected.items()},
            projected_wqi=round(projected_wqi_val, 1),
            projected_verdict=projected_verdict,
            confidence=ConfidenceLevel.LOW,
            note="Illustrative only - not a prediction. Based on simple multiplicative rules.",
        )
    
    def _get_latest_params(self, waterbody_id: str) -> Dict[str, float]:
        """Get latest parameter values for a waterbody."""
        # This would be injected from data service
        # For now, return empty - will be populated by service
        return {}
    
    def _wqi_to_verdict(self, wqi: float) -> UsabilityVerdict:
        """Convert WQI to usability verdict."""
        if wqi <= 25:
            return "drinking"
        elif wqi <= 50:
            return "bathing"
        elif wqi <= 75:
            return "irrigation"
        else:
            return "not_usable"


class WhatIfService:
    """What-if scenario service."""
    
    def __init__(self, records_df: pd.DataFrame):
        self.simulator = WhatIfSimulator(records_df)
    
    def get_scenarios(self) -> List[Dict]:
        """Get available what-if scenarios."""
        return self.simulator.get_available_scenarios()
    
    def run_scenario(
        self,
        waterbody_id: str,
        scenario_id: str,
        records_df: pd.DataFrame,
        custom_multipliers: Optional[Dict[str, float]] = None,
    ) -> WhatIfScenario:
        """Run a what-if scenario."""
        # Update simulator with current data
        self.simulator.records_df = records_df
        
        # Get latest params
        latest = self._get_latest_params(waterbody_id, records_df)
        self.simulator._get_latest_params = lambda wb_id: latest
        
        return self.simulator.run_scenario(waterbody_id, scenario_id, custom_multipliers=custom_multipliers)
    
    def _get_latest_params(self, waterbody_id: str, records_df: pd.DataFrame) -> Dict[str, float]:
        """Get latest parameter values for a waterbody."""
        wb_data = records_df[records_df["waterbody_id"] == waterbody_id]
        if wb_data.empty:
            return {}
        
        latest = wb_data.sort_values("timestamp").groupby("parameter").last()
        return latest["value"].to_dict()