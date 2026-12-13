"""
Anomaly detection for AquaTwin v2.
Isolation Forest for point anomalies, change-point detection for regime shifts.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.seasonal import seasonal_decompose
import ruptures as rpt

from backend.config import settings
from backend.schemas import AnomalyPoint, AnomalyDetectionResult, ConfidenceLevel

logger = logging.getLogger(__name__)


class AnomalyDetector:
    """Detect anomalies in water quality time series."""
    
    def __init__(self):
        self.iso_forest_params = settings.anomaly.isolation_forest.model_dump()
        self.cp_params = settings.anomaly.change_point.model_dump()
    
    def detect_isolation_forest(
        self,
        series: pd.Series,
        contamination: Optional[float] = None,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Detect point anomalies using Isolation Forest.
        
        Returns:
            (anomaly_labels, anomaly_scores) where -1 = anomaly, 1 = normal
        """
        if len(series) < 10:
            return np.ones(len(series)), np.zeros(len(series))
        
        # Prepare features: value, rolling stats, time features
        df = pd.DataFrame({"value": series.values}, index=series.index)
        
        # Lag features
        for lag in [1, 2, 3, 6, 12]:
            df[f"lag_{lag}"] = df["value"].shift(lag)
        
        # Rolling statistics
        for window in [3, 6, 12]:
            df[f"roll_mean_{window}"] = df["value"].rolling(window).mean().shift(1)
            df[f"roll_std_{window}"] = df["value"].rolling(window).std().shift(1)
        
        # Differences
        df["diff_1"] = df["value"].diff()
        df["diff_12"] = df["value"].diff(12)
        
        # Time features
        df["month"] = df.index.month
        df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
        df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
        
        # Drop NaN
        valid_mask = df.notna().all(axis=1)
        df_clean = df[valid_mask]
        if len(df_clean) < 10:
            return np.ones(len(series)), np.zeros(len(series))
        
        # Scale features
        scaler = StandardScaler()
        X = scaler.fit_transform(df_clean)
        
        # Fit Isolation Forest
        iso_forest = IsolationForest(
            n_estimators=self.iso_forest_params["n_estimators"],
            contamination=contamination or self.iso_forest_params["contamination"],
            random_state=self.iso_forest_params["random_state"],
            n_jobs=-1,
        )
        
        labels = iso_forest.fit_predict(X)
        scores = -iso_forest.score_samples(X)  # Higher = more anomalous
        
        # Map back to original series using positional boolean mask
        full_labels = np.ones(len(series))
        full_scores = np.zeros(len(series))
        full_labels[valid_mask.values] = labels
        full_scores[valid_mask.values] = scores
        
        return full_labels, full_scores
    
    def detect_change_points(
        self,
        series: pd.Series,
        min_size: Optional[int] = None,
        pen: Optional[float] = None,
    ) -> List[int]:
        """
        Detect change points using ruptures (PELT algorithm).
        
        Returns:
            List of change point indices (end of each segment)
        """
        if len(series) < 30:
            return []
        
        values = series.values
        
        # Use PELT with RBF kernel
        model = self.cp_params.get("model", "rbf")
        min_size = min_size or self.cp_params.get("min_size", 30)
        pen = pen or self.cp_params.get("pen", 10)
        
        try:
            algo = rpt.Pelt(model=model, min_size=min_size).fit(values)
            change_points = algo.predict(pen=pen)
            # Remove the last point (always len(series))
            change_points = [cp for cp in change_points if cp < len(series)]
            return change_points
        except Exception as e:
            logger.warning(f"Change point detection failed: {e}")
            return []
    
    def detect_seasonal_outliers(
        self,
        series: pd.Series,
        n_std: float = 3.0,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Detect outliers relative to seasonal pattern.
        
        Returns:
            (labels, scores)
        """
        if len(series) < 24:
            return np.ones(len(series)), np.zeros(len(series))
        
        # Decompose
        try:
            decomposition = seasonal_decompose(
                series.interpolate(method="time"),
                model="additive",
                period=12,
            )
            residuals = decomposition.resid.dropna()
            
            # Find outliers in residuals
            mean_resid = residuals.mean()
            std_resid = residuals.std()
            
            labels = np.ones(len(series))
            scores = np.zeros(len(series))
            
            for idx in residuals.index:
                pos = series.index.get_loc(idx)
                z_score = abs(residuals.loc[idx] - mean_resid) / (std_resid + 1e-10)
                scores[pos] = z_score
                if z_score > n_std:
                    labels[pos] = -1
            
            return labels, scores
        except Exception as e:
            logger.warning(f"Seasonal outlier detection failed: {e}")
            return np.ones(len(series)), np.zeros(len(series))
    
    def detect_all(
        self,
        series: pd.Series,
        parameter: str,
    ) -> List[AnomalyPoint]:
        """Run all anomaly detection methods and combine results."""
        if len(series) < 12:
            return []
        
        anomalies = []
        
        # 1. Isolation Forest
        iso_labels, iso_scores = self.detect_isolation_forest(series)
        iso_anomaly_indices = np.where(iso_labels == -1)[0]
        
        for idx in iso_anomaly_indices:
            timestamp = series.index[idx]
            value = series.iloc[idx]
            window = series[max(0, idx-12):idx]
            if len(window) >= 3:
                expected = [float(window.mean() - 2*window.std()), float(window.mean() + 2*window.std())]
            else:
                expected = [float(series.mean() - 2*series.std()), float(series.mean() + 2*series.std())]
            
            anomalies.append(AnomalyPoint(
                timestamp=timestamp,
                parameter=parameter,
                value=float(value),
                expected_range=expected,
                anomaly_score=float(iso_scores[idx]),
                method="isolation_forest",
                severity=self._score_to_severity(iso_scores[idx]),
            ))
        
        # 2. Change Points
        cp_indices = self.detect_change_points(series)
        
        for cp_idx in cp_indices:
            if cp_idx < len(series):
                timestamp = series.index[cp_idx]
                value = series.iloc[cp_idx]
                
                before = series[max(0, cp_idx-12):cp_idx]
                after = series[cp_idx:min(len(series), cp_idx+12)]
                
                if len(before) >= 3 and len(after) >= 3:
                    change_magnitude = abs(after.mean() - before.mean()) / (before.std() + 1e-10)
                    expected = [float(before.mean() - 2*before.std()), float(before.mean() + 2*before.std())]
                    
                    anomalies.append(AnomalyPoint(
                        timestamp=timestamp,
                        parameter=parameter,
                        value=float(value),
                        expected_range=expected,
                        anomaly_score=float(min(change_magnitude, 10)),
                        method="change_point",
                        severity=self._score_to_severity(change_magnitude),
                    ))
        
        # 3. Seasonal Outliers
        seas_labels, seas_scores = self.detect_seasonal_outliers(series)
        seas_anomaly_indices = np.where(seas_labels == -1)[0]
        
        for idx in seas_anomaly_indices:
            timestamp = series.index[idx]
            value = series.iloc[idx]
            window = series[max(0, idx-12):idx+1]
            expected = [float(window.mean() - 2*window.std()), float(window.mean() + 2*window.std())]
            
            anomalies.append(AnomalyPoint(
                timestamp=timestamp,
                parameter=parameter,
                value=float(value),
                expected_range=expected,
                anomaly_score=float(seas_scores[idx]),
                method="seasonal_outlier",
                severity=self._score_to_severity(seas_scores[idx]),
            ))
        
        # Deduplicate: keep highest severity for same timestamp/parameter
        seen = {}
        for a in anomalies:
            key = (a.timestamp, a.parameter)
            if key not in seen or self._severity_rank(a.severity) > self._severity_rank(seen[key].severity):
                seen[key] = a
        
        # Sort by timestamp
        result = sorted(seen.values(), key=lambda x: x.timestamp)
        
        return result
    
    def _score_to_severity(self, score: float) -> str:
        """Convert anomaly score to severity level."""
        if score > 5:
            return "high"
        elif score > 2:
            return "medium"
        else:
            return "low"
    
    def _severity_rank(self, severity: str) -> int:
        return {"high": 3, "medium": 2, "low": 1}.get(severity, 0)


class AnomalyService:
    """Anomaly detection service."""
    
    def __init__(self):
        self.detector = AnomalyDetector()
    
    def detect_waterbody_anomalies(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        parameters: Optional[List[str]] = None,
        lookback_months: int = 6,
    ) -> AnomalyDetectionResult:
        """Detect anomalies for all parameters at a waterbody."""
        waterbody_data = records_df[records_df["waterbody_id"] == waterbody_id].copy()
        
        if parameters is None:
            parameters = waterbody_data["parameter"].unique().tolist()
        
        all_anomalies = []
        
        for param in parameters:
            param_data = waterbody_data[waterbody_data["parameter"] == param].copy()
            if len(param_data) < 12:
                continue
            
            # Create regular monthly series
            param_data["timestamp"] = pd.to_datetime(param_data["timestamp"])
            param_series = param_data.set_index("timestamp")["value"].sort_index()
            param_series = param_series.resample("MS").mean().interpolate(method="time").ffill().bfill()
            
            anomalies = self.detector.detect_all(param_series, param)
            all_anomalies.extend(anomalies)
        
        # Sort by timestamp
        all_anomalies.sort(key=lambda x: x.timestamp)
        
        # Recent anomalies (last 6 months)
        cutoff = pd.Timestamp.now() - pd.DateOffset(months=lookback_months)
        recent = [a for a in all_anomalies if a.timestamp >= cutoff]
        
        return AnomalyDetectionResult(
            waterbody_id=waterbody_id,
            parameter="all" if len(parameters) > 1 else parameters[0],
            anomalies=all_anomalies,
            total_anomalies=len(all_anomalies),
            anomaly_rate=len(all_anomalies) / max(1, len(waterbody_data)),
            recent_anomalies=recent,
        )
    
    def get_anomaly_summary(self, result: AnomalyDetectionResult) -> Dict:
        """Get summary statistics for anomalies."""
        if not result.anomalies:
            return {"total": 0, "by_method": {}, "by_severity": {}, "by_parameter": {}}
        
        by_method = {}
        by_severity = {"high": 0, "medium": 0, "low": 0}
        by_parameter = {}
        
        for a in result.anomalies:
            by_method[a.method] = by_method.get(a.method, 0) + 1
            by_severity[a.severity] = by_severity.get(a.severity, 0) + 1
            by_parameter[a.parameter] = by_parameter.get(a.parameter, 0) + 1
        
        return {
            "total": result.total_anomalies,
            "anomaly_rate": result.anomaly_rate,
            "by_method": by_method,
            "by_severity": by_severity,
            "by_parameter": by_parameter,
            "recent_count": len(result.recent_anomalies),
        }