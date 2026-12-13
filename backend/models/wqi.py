"""
Water Quality Index (WQI) computation for AquaTwin v2.
Implements weighted arithmetic WQI (Brown et al.) and CCME WQI.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.config import settings
from backend.schemas import WQIResult, ConfidenceLevel, DataTier

logger = logging.getLogger(__name__)


# Parameter weights for WQI (based on relative importance for drinking water)
WQI_WEIGHTS = {
    "ph": 0.11,
    "tds": 0.10,
    "turbidity": 0.08,
    "fluoride": 0.10,
    "arsenic": 0.15,
    "nitrate": 0.10,
    "iron": 0.05,
    "manganese": 0.03,
    "total_hardness": 0.05,
    "chloride": 0.05,
    "sulfate": 0.04,
    "total_coliform": 0.10,
    "e_coli": 0.10,
    "lead": 0.05,
    "cadmium": 0.05,
    "chromium": 0.03,
    "mercury": 0.03,
    "ammonia": 0.03,
    "phosphate": 0.02,
    "dissolved_oxygen": 0.05,
    "bod": 0.04,
    "cod": 0.03,
}

# WQI Categories
WQI_CATEGORIES = [
    (0, 25, "Excellent"),
    (25, 50, "Good"),
    (50, 75, "Poor"),
    (75, 100, "Very Poor"),
    (100, float("inf"), "Unsuitable"),
]


def compute_subindex(value: float, parameter: str, standards: Dict) -> float:
    """
    Compute sub-index for a single parameter.
    Uses linear interpolation between 0 (ideal) and 100 (limit).
    """
    std = standards.get(parameter)
    if not std:
        return 0.0

    # For pH (optimal range) - check before generic max/min since pH has both
    if parameter == "ph" and "min" in std and "max" in std and std["min"] is not None and std["max"] is not None:
        min_val, max_val = std["min"], std["max"]
        optimal = (min_val + max_val) / 2
        if min_val <= value <= max_val:
            return abs(value - optimal) / ((max_val - min_val) / 2) * 50
        return 100.0
    
    # For parameters with max limit
    if "max" in std and std["max"] is not None:
        limit = std["max"]
        if value <= 0:
            return 0.0
        elif limit == 0:
            return 100.0 if value > 0 else 0.0
        elif value >= limit:
            return 100.0
        else:
            return (value / limit) * 100
    
    # For parameters with min limit (e.g., DO)
    if "min" in std and std["min"] is not None:
        limit = std["min"]
        if value >= limit:
            return 0.0
        elif value <= 0:
            return 100.0
        else:
            return ((limit - value) / limit) * 100
    
    return 0.0


def compute_wqi_arithmetic(
    param_values: Dict[str, float],
    standards: Dict,
    weights: Optional[Dict[str, float]] = None,
) -> Tuple[float, Dict[str, float]]:
    """
    Compute Weighted Arithmetic Water Quality Index.
    
    WQI = sum(w_i * q_i) / sum(w_i)
    where q_i = subindex for parameter i (0-100)
    """
    weights = weights or WQI_WEIGHTS
    
    subindices = {}
    weighted_sum = 0.0
    weight_sum = 0.0
    
    for param, value in param_values.items():
        if param in weights and param in standards:
            subindex = compute_subindex(value, param, standards)
            subindices[param] = subindex
            weighted_sum += weights[param] * subindex
            weight_sum += weights[param]
    
    if weight_sum == 0:
        return 0.0, subindices
    
    wqi = weighted_sum / weight_sum
    return wqi, subindices


def compute_ccme_wqi(
    param_values: Dict[str, float],
    standards: Dict,
) -> Tuple[float, Dict]:
    """
    Compute CCME Water Quality Index (Canadian Council of Ministers of the Environment).
    
    Three factors:
    F1 = Scope = % of parameters that exceed guidelines
    F2 = Frequency = % of tests that exceed guidelines
    F3 = Amplitude = normalized sum of excursions
    
    WQI = 100 - (sqrt(F1^2 + F2^2 + F3^2) / sqrt(3)) * 100
    """
    n_params = 0
    n_failed_params = 0
    n_tests = 0
    n_failed_tests = 0
    excursions = []
    
    for param, value in param_values.items():
        std = standards.get(param)
        if not std:
            continue
        
        n_params += 1
        n_tests += 1
        
        exceeded = False
        if "max" in std and std["max"] is not None:
            if value > std["max"]:
                exceeded = True
                excursion = (value / std["max"]) - 1
                excursions.append(excursion)
        elif "min" in std and std["min"] is not None:
            if value < std["min"]:
                exceeded = True
                excursion = (std["min"] / value) - 1
                excursions.append(excursion)
        
        if exceeded:
            n_failed_params += 1
            n_failed_tests += 1
    
    if n_params == 0:
        return 100.0, {}
    
    F1 = (n_failed_params / n_params) * 100
    F2 = (n_failed_tests / n_tests) * 100
    
    if excursions:
        nse = sum(excursions) / n_tests  # Normalized sum of excursions
        F3 = (nse / (0.01 * nse + 0.01)) * 100  # Asymptotic function
    else:
        F3 = 0
    
    wqi = 100 - (np.sqrt(F1**2 + F2**2 + F3**2) / np.sqrt(3))
    wqi = max(0, min(100, wqi))
    
    details = {
        "F1_scope": F1,
        "F2_frequency": F2,
        "F3_amplitude": F3,
        "n_params": n_params,
        "n_failed_params": n_failed_params,
        "excursions": excursions,
    }
    
    return wqi, details


def get_wqi_category(wqi: float) -> str:
    """Get WQI category label."""
    for low, high, label in WQI_CATEGORIES:
        if low <= wqi < high:
            return label
    return "Unsuitable"


class WQIService:
    """Water Quality Index computation service."""
    
    def __init__(self):
        self.standards = settings.standards.drinking.model_dump()
        self.weights = WQI_WEIGHTS
    
    def compute_waterbody_wqi(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        method: str = "arithmetic",
    ) -> Optional[Dict]:
        """Compute WQI for a waterbody using latest data."""
        # Get latest value for each parameter
        latest = records_df[records_df["waterbody_id"] == waterbody_id].sort_values(
            "timestamp"
        ).groupby("parameter").last()
        
        if latest.empty:
            return None
        
        param_values = latest["value"].to_dict()
        
        if method == "arithmetic":
            wqi, subindices = compute_wqi_arithmetic(param_values, self.standards, self.weights)
        elif method == "ccme":
            wqi, details = compute_ccme_wqi(param_values, self.standards)
            subindices = {k: v for k, v in details.items() if k not in ["F1_scope", "F2_frequency", "F3_amplitude", "n_params", "n_failed_params", "excursions"]}
        else:
            raise ValueError(f"Unknown WQI method: {method}")
        
        category = get_wqi_category(wqi)
        
        # Confidence based on number of parameters
        n_params = len(param_values)
        if n_params >= 15:
            confidence = "high"
        elif n_params >= 10:
            confidence = "medium"
        elif n_params >= 5:
            confidence = "low"
        else:
            confidence = "insufficient"
        
        return {
            "wqi": round(wqi, 1),
            "category": category,
            "sub_indices": {k: round(v, 1) for k, v in subindices.items()},
            "parameters_used": list(param_values.keys()),
            "confidence": confidence,
            "tier": DataTier.MODELLED,
        }
    
    def rank_waterbodies(
        self,
        records_df: pd.DataFrame,
        waterbody_ids: List[str],
        method: str = "arithmetic",
    ) -> List[Dict]:
        """Rank multiple waterbodies by WQI."""
        results = []
        for wb_id in waterbody_ids:
            try:
                wqi_data = self.compute_waterbody_wqi(wb_id, records_df, method)
                if wqi_data:
                    wqi_data["waterbody_id"] = wb_id
                    results.append(wqi_data)
            except Exception as e:
                logger.warning(f"WQI computation failed for {wb_id}: {e}")
        
        # Sort by WQI (lower is better)
        results.sort(key=lambda x: x["wqi"])
        return results
    
    def rank_by_region(
        self,
        records_df: pd.DataFrame,
        waterbodies_gdf,
        region_column: str,
        region_value: str,
        method: str = "arithmetic",
    ) -> List[Dict]:
        """Rank waterbodies in a specific region (district/state/basin)."""
        region_waterbodies = waterbodies_gdf[waterbodies_gdf[region_column] == region_value]
        waterbody_ids = region_waterbodies["id"].tolist()
        return self.rank_waterbodies(records_df, waterbody_ids, method)