"""
Data processing utilities for AquaTwin v2.
Cleaning, interpolation, validation, and fusion of multi-source data.
"""
from __future__ import annotations

import logging
import warnings
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any

import numpy as np
import pandas as pd
from scipy import interpolate
from scipy.stats import zscore

from backend.config import settings

logger = logging.getLogger(__name__)


class DataProcessor:
    """Main data processing pipeline."""
    
    def __init__(self):
        self.max_gap_days = settings.data.max_interpolation_gap_days
        self.confidence_threshold = settings.data.confidence_warning_threshold
    
    def clean_records(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardize water quality records."""
        if df.empty:
            return df
        
        df = df.copy()
        
        # Ensure required columns
        required = ["waterbody_id", "parameter", "value", "unit", "timestamp"]
        for col in required:
            if col not in df.columns:
                raise ValueError(f"Missing required column: {col}")
        
        # Convert timestamp
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        
        # Remove duplicates
        df = df.drop_duplicates(subset=["waterbody_id", "parameter", "timestamp"], keep="first")
        
        # Sort
        df = df.sort_values(["waterbody_id", "parameter", "timestamp"]).reset_index(drop=True)
        
        # Flag outliers per waterbody/parameter using modified z-score
        df["is_outlier"] = False
        for (waterbody_id, parameter), group in df.groupby(["waterbody_id", "parameter"]):
            if len(group) >= 4:
                values = group["value"].values
                median = np.median(values)
                mad = np.median(np.abs(values - median))
                if mad > 0:
                    modified_z = 0.6745 * (values - median) / mad
                    outlier_idx = group.index[np.abs(modified_z) > 3.5]
                    df.loc[outlier_idx, "is_outlier"] = True
        
        # Standardize units
        df["unit"] = df.apply(lambda row: self._standardize_unit(row["parameter"], row["unit"]), axis=1)
        
        # Convert to standard units where needed
        df = self._convert_units(df)
        
        return df
    
    def _standardize_unit(self, parameter: str, unit: str) -> str:
        """Standardize parameter units."""
        unit = str(unit).strip().lower()
        
        if parameter in ["ph"]:
            return ""
        elif parameter in ["tds", "fluoride", "arsenic", "nitrate", "iron", "manganese",
                          "calcium", "magnesium", "chloride", "sulfate", "lead",
                          "cadmium", "chromium", "mercury", "ammonia", "phosphate",
                          "dissolved_oxygen", "bod", "cod"]:
            if unit in ["mg/l", "mg/l.", "ppm", "milligram per liter"]:
                return "mg/L"
            elif unit in ["µg/l", "ug/l", "ppb", "microgram per liter"]:
                return "µg/L"
        elif parameter in ["total_coliform", "e_coli", "fecal_coliform"]:
            if unit in ["mpn/100ml", "mpn/100 ml", "cfu/100ml"]:
                return "MPN/100ml"
        elif parameter in ["turbidity"]:
            if unit in ["ntu", "fnu"]:
                return "NTU"
        elif parameter in ["ec", "conductivity"]:
            if unit in ["µs/cm", "us/cm", "microsiemens/cm"]:
                return "µS/cm"
        
        return unit
    
    def _convert_units(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert values to standard units."""
        df = df.copy()
        
        # µg/L to mg/L conversion
        ug_to_mg = df["unit"] == "µg/L"
        mg_params = ["fluoride", "arsenic", "lead", "cadmium", "chromium", "mercury"]
        mask = ug_to_mg & df["parameter"].isin(mg_params)
        df.loc[mask, "value"] = df.loc[mask, "value"] / 1000
        df.loc[mask, "unit"] = "mg/L"
        
        return df
    
    def interpolate_gaps(
        self,
        df: pd.DataFrame,
        method: str = "time",
        max_gap_days: Optional[int] = None,
    ) -> pd.DataFrame:
        """Interpolate missing values in time series."""
        if df.empty:
            return df
        
        max_gap = max_gap_days or self.max_gap_days
        df = df.copy()
        df = df.sort_values(["waterbody_id", "parameter", "timestamp"])
        
        interpolated_rows = []
        
        for (waterbody_id, parameter), group in df.groupby(["waterbody_id", "parameter"]):
            group = group.sort_values("timestamp").reset_index(drop=True)
            
            if len(group) < 2:
                continue
            
            # Create regular time grid (monthly)
            start = group["timestamp"].min()
            end = group["timestamp"].max()
            regular_dates = pd.date_range(start, end, freq="MS")
            
            # Interpolate
            if method == "time":
                f = interpolate.interp1d(
                    group["timestamp"].astype(np.int64),
                    group["value"],
                    kind="linear",
                    bounds_error=False,
                    fill_value="extrapolate",
                )
                interp_values = f(regular_dates.astype(np.int64))
            elif method == "spline":
                if len(group) >= 4:
                    f = interpolate.UnivariateSpline(
                        group["timestamp"].astype(np.int64),
                        group["value"],
                        k=min(3, len(group)-1),
                        s=len(group) * 0.1,
                    )
                    interp_values = f(regular_dates.astype(np.int64))
                else:
                    interp_values = np.interp(
                        regular_dates.astype(np.int64),
                        group["timestamp"].astype(np.int64),
                        group["value"],
                    )
            else:
                interp_values = np.interp(
                    regular_dates.astype(np.int64),
                    group["timestamp"].astype(np.int64),
                    group["value"],
                )
            
            # Calculate gaps
            original_dates = group["timestamp"].values
            for i, date in enumerate(regular_dates):
                idx_before = np.searchsorted(original_dates, date, side="right") - 1
                idx_after = np.searchsorted(original_dates, date, side="left")
                
                gap_before = (date - original_dates[idx_before]).days if idx_before >= 0 else max_gap + 1
                gap_after = (original_dates[idx_after] - date).days if idx_after < len(original_dates) else max_gap + 1
                min_gap = min(gap_before, gap_after)
                
                is_interpolated = min_gap > 0
                confidence = 1.0 - min(min_gap / max_gap, 1.0) * 0.5 if is_interpolated else 1.0
                
                if min_gap <= max_gap or min_gap == 0:
                    interpolated_rows.append({
                        "waterbody_id": waterbody_id,
                        "parameter": parameter,
                        "value": float(interp_values[i]),
                        "unit": group["unit"].iloc[0],
                        "timestamp": date,
                        "tier": "interpolated" if is_interpolated else group["tier"].iloc[0],
                        "confidence": float(confidence),
                        "source": group["source"].iloc[0] if "source" in group.columns else "interpolated",
                    })
        
        if interpolated_rows:
            interp_df = pd.DataFrame(interpolated_rows)
            combined = pd.concat([df, interp_df], ignore_index=True)
            combined = combined.drop_duplicates(
                subset=["waterbody_id", "parameter", "timestamp"],
                keep="first"
            )
            return combined.sort_values(["waterbody_id", "parameter", "timestamp"]).reset_index(drop=True)
        
        return df
    
    def fuse_multi_source(
        self,
        dataframes: List[pd.DataFrame],
        priority: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """Fuse data from multiple sources with priority handling."""
        if not dataframes:
            return pd.DataFrame()
        
        if len(dataframes) == 1:
            return dataframes[0]
        
        # Add source column if missing
        for i, df in enumerate(dataframes):
            if "source" not in df.columns:
                df["source"] = f"source_{i}"
        
        combined = pd.concat(dataframes, ignore_index=True)
        
        # Sort by priority if provided
        if priority:
            source_priority = {src: i for i, src in enumerate(priority)}
            combined["_priority"] = combined["source"].map(source_priority).fillna(len(priority))
            combined = combined.sort_values("_priority")
        
        # Deduplicate: keep highest priority (first after sort)
        combined = combined.drop_duplicates(
            subset=["waterbody_id", "parameter", "timestamp"],
            keep="first"
        ).drop(columns=["_priority"], errors="ignore")
        
        return combined.sort_values(["waterbody_id", "parameter", "timestamp"]).reset_index(drop=True)
    
    def compute_data_quality_flags(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute data quality flags and confidence scores."""
        df = df.copy()
        
        # Completeness per waterbody/parameter/year
        df["year"] = df["timestamp"].dt.year
        completeness = df.groupby(["waterbody_id", "parameter", "year"]).size().reset_index(name="count")
        expected = 12  # Monthly samples
        completeness["completeness"] = (completeness["count"] / expected).clip(0, 1)
        
        df = df.merge(completeness, on=["waterbody_id", "parameter", "year"], how="left")
        
        # Temporal consistency (no impossible jumps)
        df = df.sort_values(["waterbody_id", "parameter", "timestamp"])
        for (waterbody_id, parameter), group in df.groupby(["waterbody_id", "parameter"]):
            if len(group) >= 3:
                values = group["value"].values
                diffs = np.diff(values)
                if np.std(diffs) > 0:
                    z_diffs = np.abs(diffs) / np.std(diffs)
                    jump_indices = group.index[1:][z_diffs > 3]
                    df.loc[jump_indices, "temporal_flag"] = "large_jump"
        
        # Overall confidence
        if "confidence" not in df.columns:
            df["confidence"] = 1.0
        
        # Reduce confidence for interpolated, flagged, or incomplete data
        df.loc[df.get("tier", "") == "interpolated", "confidence"] *= 0.7
        df.loc[df.get("temporal_flag", "") == "large_jump", "confidence"] *= 0.5
        df.loc[df["completeness"] < 0.5, "confidence"] *= 0.8
        
        df["confidence"] = df["confidence"].clip(0, 1)
        
        return df
    
    def aggregate_seasonal(self, df: pd.DataFrame, freq: str = "M") -> pd.DataFrame:
        """Aggregate to seasonal/monthly statistics."""
        if df.empty:
            return df
        
        df = df.copy()
        df["period"] = df["timestamp"].dt.to_period(freq)
        
        agg = df.groupby(["waterbody_id", "parameter", "period"]).agg(
            mean=("value", "mean"),
            median=("value", "median"),
            std=("value", "std"),
            min=("value", "min"),
            max=("value", "max"),
            count=("value", "count"),
            confidence=("confidence", "mean"),
        ).reset_index()
        
        agg["timestamp"] = agg["period"].dt.to_timestamp()
        return agg.drop(columns=["period"])
    
    def validate_against_standards(
        self,
        df: pd.DataFrame,
        standards: Dict[str, Dict],
    ) -> pd.DataFrame:
        """Validate records against water quality standards."""
        df = df.copy()
        df["exceeds_limit"] = False
        df["limit_value"] = np.nan
        df["limit_type"] = ""
        
        for param, std in standards.items():
            mask = df["parameter"] == param
            if not mask.any():
                continue
            
            if "max" in std and std["max"] is not None:
                df.loc[mask, "exceeds_limit"] = df.loc[mask, "value"] > std["max"]
                df.loc[mask, "limit_value"] = std["max"]
                df.loc[mask, "limit_type"] = "max"
            elif "min" in std and std["min"] is not None:
                df.loc[mask, "exceeds_limit"] = df.loc[mask, "value"] < std["min"]
                df.loc[mask, "limit_value"] = std["min"]
                df.loc[mask, "limit_type"] = "min"
        
        return df


def resample_to_regular(
    df: pd.DataFrame,
    freq: str = "MS",
    method: str = "linear",
) -> pd.DataFrame:
    """Resample irregular time series to regular frequency."""
    if df.empty:
        return df
    
    result_dfs = []
    for (waterbody_id, parameter), group in df.groupby(["waterbody_id", "parameter"]):
        group = group.set_index("timestamp").sort_index()
        group = group.asfreq(freq)
        
        if method == "linear":
            group["value"] = group["value"].interpolate(method="time")
        elif method == "ffill":
            group["value"] = group["value"].ffill()
        
        group["waterbody_id"] = waterbody_id
        group["parameter"] = parameter
        group["is_resampled"] = True
        result_dfs.append(group.reset_index())
    
    return pd.concat(result_dfs, ignore_index=True) if result_dfs else pd.DataFrame()