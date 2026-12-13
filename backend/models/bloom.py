"""
Algal bloom risk predictor for AquaTwin v2.
Predicts bloom risk 1-2 weeks ahead from temperature, rainfall, nutrients, past chlorophyll.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler

from backend.config import settings
from backend.schemas import BloomRiskResult, ConfidenceLevel, DataTier

logger = logging.getLogger(__name__)


class BloomRiskPredictor:
    """Predict algal bloom risk from environmental conditions."""
    
    def __init__(self):
        self.model = RandomForestClassifier(
            n_estimators=100,
            max_depth=10,
            random_state=42,
            n_jobs=-1,
            class_weight="balanced",
        )
        self.scaler = StandardScaler()
        self.is_fitted = False
        self.feature_names: List[str] = []
    
    def _prepare_features(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        satellite_df: pd.DataFrame,
        weather_df: pd.DataFrame,
    ) -> Tuple[pd.DataFrame, pd.Series]:
        """Prepare features for bloom prediction."""
        # Get recent data (last 30 days)
        cutoff = pd.Timestamp.now() - pd.Timedelta(days=30)
        
        # Water quality features (nutrients)
        wq_data = records_df[
            (records_df["waterbody_id"] == waterbody_id) &
            (records_df["timestamp"] >= cutoff)
        ].copy()
        
        # Satellite features (chlorophyll, turbidity)
        sat_data = satellite_df[
            (satellite_df["waterbody_id"] == waterbody_id) &
            (satellite_df["timestamp"] >= cutoff)
        ].copy() if satellite_df is not None and len(satellite_df) > 0 else pd.DataFrame()
        
        # Weather features
        wth_data = weather_df[
            (weather_df["waterbody_id"] == waterbody_id) &
            (weather_df["timestamp"] >= cutoff)
        ].copy() if weather_df is not None and len(weather_df) > 0 else pd.DataFrame()
        
        # Aggregate daily
        features = {}
        
        # Nutrient features
        if len(wq_data) > 0:
            for param in ["nitrate", "phosphate", "ammonia", "total_phosphorus", "total_nitrogen"]:
                param_data = wq_data[wq_data["parameter"] == param]
                if len(param_data) > 0:
                    features[f"wq_{param}_mean"] = param_data["value"].mean()
                    features[f"wq_{param}_max"] = param_data["value"].max()
                    features[f"wq_{param}_trend"] = self._compute_trend(param_data.sort_values("timestamp")["value"])
        
        # Satellite features
        if len(sat_data) > 0:
            features["sat_chl_mean"] = sat_data["chlorophyll_ugl"].mean() if "chlorophyll_ugl" in sat_data.columns else 0
            features["sat_chl_max"] = sat_data["chlorophyll_ugl"].max() if "chlorophyll_ugl" in sat_data.columns else 0
            features["sat_chl_trend"] = self._compute_trend(sat_data.sort_values("timestamp")["chlorophyll_ugl"])
            features["sat_turb_mean"] = sat_data["turbidity_ntu"].mean() if "turbidity_ntu" in sat_data.columns else 0
            features["sat_ndwi_mean"] = sat_data["ndwi"].mean() if "ndwi" in sat_data.columns else 0
        
        # Weather features
        if len(wth_data) > 0:
            features["wth_temp_mean"] = wth_data["temperature"].mean() if "temperature" in wth_data.columns else 25
            features["wth_temp_max"] = wth_data["temperature"].max() if "temperature" in wth_data.columns else 30
            features["wth_rain_sum"] = wth_data["rainfall"].sum() if "rainfall" in wth_data.columns else 0
            features["wth_rain_days"] = (wth_data["rainfall"] > 1).sum() if "rainfall" in wth_data.columns else 0
            features["wth_wind_mean"] = wth_data["wind_speed"].mean() if "wind_speed" in wth_data.columns else 2
        
        # Time features
        now = pd.Timestamp.now()
        features["month"] = now.month
        features["month_sin"] = np.sin(2 * np.pi * now.month / 12)
        features["month_cos"] = np.cos(2 * np.pi * now.month / 12)
        
        # Create target: bloom risk based on recent chlorophyll
        bloom_risk = 0
        if len(sat_data) > 0 and "chlorophyll_ugl" in sat_data.columns:
            recent_chl = sat_data.sort_values("timestamp").tail(3)["chlorophyll_ugl"].mean()
            if recent_chl > 30:
                bloom_risk = 2  # High
            elif recent_chl > 15:
                bloom_risk = 1  # Medium
            else:
                bloom_risk = 0  # Low
        
        return pd.DataFrame([features]), pd.Series([bloom_risk])
    
    def _compute_trend(self, values: pd.Series) -> float:
        """Compute trend slope."""
        if len(values) < 3:
            return 0.0
        x = np.arange(len(values))
        try:
            slope, _ = np.polyfit(x, values, 1)
            return float(slope)
        except:
            return 0.0
    
    def train(
        self,
        waterbody_ids: List[str],
        records_df: pd.DataFrame,
        satellite_df: pd.DataFrame,
        weather_df: pd.DataFrame,
    ) -> None:
        """Train the bloom risk model on historical data."""
        X_list = []
        y_list = []
        
        for wb_id in waterbody_ids:
            try:
                X, y = self._prepare_features(wb_id, records_df, satellite_df, weather_df)
                X_list.append(X)
                y_list.append(y)
            except Exception as e:
                logger.warning(f"Failed to prepare features for {wb_id}: {e}")
        
        if X_list:
            X_combined = pd.concat(X_list, ignore_index=True)
            y_combined = pd.concat(y_list, ignore_index=True)
            
            # Fill NaN
            X_combined = X_combined.fillna(0)
            
            self.feature_names = X_combined.columns.tolist()
            
            # Scale features
            X_scaled = self.scaler.fit_transform(X_combined)
            
            # Train
            self.model.fit(X_scaled, y_combined)
            self.is_fitted = True
            logger.info(f"Bloom risk model trained on {len(X_combined)} samples")
    
    def predict(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        satellite_df: pd.DataFrame,
        weather_df: pd.DataFrame,
        forecast_days: int = 14,
    ) -> BloomRiskResult:
        """Predict bloom risk for the next 1-2 weeks."""
        if not self.is_fitted:
            # Return heuristic prediction
            return self._heuristic_prediction(waterbody_id, records_df, satellite_df)
        
        try:
            X, _ = self._prepare_features(waterbody_id, records_df, satellite_df, None)
            X = X.fillna(0)
            X = X[self.feature_names]  # Ensure column order
            X_scaled = self.scaler.transform(X)
            
            probas = self.model.predict_proba(X_scaled)[0]
            pred_class = self.model.predict(X_scaled)[0]
            
            risk_levels = ["low", "medium", "high"]
            risk_level = risk_levels[pred_class]
            probability = float(probas[pred_class])
            
            # Factors
            factors = dict(zip(self.feature_names, X.iloc[0].values))
            
            return BloomRiskResult(
                waterbody_id=waterbody_id,
                risk_level=risk_level,
                probability=probability,
                factors=factors,
                forecast_days=14,
                confidence="medium",
                tier="modelled",
            )
        except Exception as e:
            logger.warning(f"Bloom prediction failed: {e}")
            return self._heuristic_prediction(waterbody_id, records_df, satellite_df)
    
    def _heuristic_prediction(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        satellite_df: pd.DataFrame,
    ) -> BloomRiskResult:
        """Heuristic bloom risk prediction when model not available."""
        # Get recent chlorophyll from satellite
        recent_chl = 0
        if satellite_df is not None and len(satellite_df) > 0:
            sat_data = satellite_df[satellite_df["waterbody_id"] == waterbody_id]
            if len(sat_data) > 0 and "chlorophyll_ugl" in sat_data.columns:
                recent_chl = sat_data.sort_values("timestamp").tail(3)["chlorophyll_ugl"].mean()
        
        # Get recent nutrients
        nitrate = 0
        phosphate = 0
        temp = 25
        
        if records_df is not None:
            recent = records_df[records_df["waterbody_id"] == waterbody_id]
            if len(recent) > 0:
                for param in ["nitrate", "phosphate"]:
                    param_data = recent[recent["parameter"] == param]
                    if len(param_data) > 0:
                        if param == "nitrate":
                            nitrate = param_data.sort_values("timestamp").tail(3)["value"].mean()
                        else:
                            phosphate = param_data.sort_values("timestamp").tail(3)["value"].mean()
        
        # Heuristic rules
        risk_score = 0
        
        # Chlorophyll trend
        if recent_chl > 25:
            risk_score += 3
        elif recent_chl > 15:
            risk_score += 2
        elif recent_chl > 10:
            risk_score += 1
        
        # Nutrients
        if nitrate > 20:
            risk_score += 2
        elif nitrate > 10:
            risk_score += 1
        
        if phosphate > 0.1:
            risk_score += 2
        elif phosphate > 0.05:
            risk_score += 1
        
        # Season (monsoon = higher risk)
        month = datetime.now().month
        if month in [6, 7, 8, 9]:
            risk_score += 1
        
        if risk_score >= 5:
            risk_level = "high"
            probability = 0.7
        elif risk_score >= 3:
            risk_level = "medium"
            probability = 0.4
        else:
            risk_level = "low"
            probability = 0.15
        
        return BloomRiskResult(
            waterbody_id=waterbody_id,
            risk_level=risk_level,
            probability=probability,
            factors={
                "recent_chlorophyll": recent_chl,
                "nitrate": nitrate,
                "phosphate": phosphate,
                "season_factor": month in [6, 7, 8, 9],
            },
            forecast_days=14,
            confidence="low",
            tier="modelled",
        )


class BloomRiskService:
    """Bloom risk prediction service."""
    
    def __init__(self):
        self.predictor = BloomRiskPredictor()
    
    def predict_bloom_risk(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        satellite_df: pd.DataFrame,
        weather_df: pd.DataFrame = None,
        forecast_days: int = 14,
    ) -> BloomRiskResult:
        """Predict bloom risk for a waterbody."""
        # Try to use cached model or train on demand
        if not self.predictor.is_fitted:
            # Train on available waterbodies
            waterbody_ids = records_df["waterbody_id"].unique().tolist()[:5]
            self.predictor.train(waterbody_ids, records_df, satellite_df, weather_df)
        
        return self.predictor.predict(
            waterbody_id, records_df, satellite_df, weather_df, forecast_days
        )


from datetime import datetime