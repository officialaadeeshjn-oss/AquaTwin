"""
Time series forecasting models for AquaTwin v2.
Implements SARIMA, XGBoost, and ensemble forecasting with uncertainty.
"""
from __future__ import annotations

import logging
import warnings
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any

import numpy as np
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.tsa.seasonal import seasonal_decompose
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import TimeSeriesSplit
import xgboost as xgb

from backend.config import settings
from backend.schemas import ForecastPoint, ForecastResult, ConfidenceLevel, DataTier

logger = logging.getLogger(__name__)
from statsmodels.tools.sm_exceptions import ConvergenceWarning
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=ConvergenceWarning)


class ForecastModel:
    """Base class for forecast models."""
    
    def __init__(self, name: str):
        self.name = name
        self.is_fitted = False
        self.train_data: Optional[pd.Series] = None
    
    def fit(self, series: pd.Series) -> None:
        self.train_data = series.copy()
        self.is_fitted = True
    
    def predict(self, steps: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Return (predictions, lower_bound, upper_bound)."""
        raise NotImplementedError
    
    def backtest(self, series: pd.Series, test_size: int) -> Dict[str, float]:
        """Backtest on historical data."""
        if len(series) < test_size + 10:
            return {"mae": np.nan, "rmse": np.nan}
        
        train = series[:-test_size]
        test = series[-test_size:]
        
        self.fit(train)
        preds, _, _ = self.predict(len(test))
        
        mae = mean_absolute_error(test.values, preds)
        rmse = np.sqrt(mean_squared_error(test.values, preds))
        
        return {"mae": mae, "rmse": rmse}


class SARIMAModel(ForecastModel):
    """SARIMA forecasting with automatic order selection."""
    
    def __init__(self, order: Tuple[int, int, int] = (1, 1, 1),
                 seasonal_order: Tuple[int, int, int, int] = (1, 1, 1, 12)):
        super().__init__("SARIMA")
        self.order = order
        self.seasonal_order = seasonal_order
        self.model = None
        self.fitted_model = None
    
    def fit(self, series: pd.Series) -> None:
        super().fit(series)
        
        # Handle missing values
        series_clean = series.interpolate(method="time").ffill().bfill()
        
        try:
            self.model = SARIMAX(
                series_clean,
                order=self.order,
                seasonal_order=self.seasonal_order,
                enforce_stationarity=False,
                enforce_invertibility=False,
            )
            self.fitted_model = self.model.fit(disp=False, maxiter=50)
        except Exception as e:
            logger.warning(f"SARIMA fit failed: {e}, trying simpler model")
            try:
                self.model = SARIMAX(
                    series_clean,
                    order=(1, 1, 0),
                    seasonal_order=(0, 1, 1, 12),
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                )
                self.fitted_model = self.model.fit(disp=False, maxiter=50)
            except Exception as e2:
                logger.error(f"SARIMA fallback failed: {e2}")
                raise
    
    def predict(self, steps: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        if not self.is_fitted or self.fitted_model is None:
            raise ValueError("Model not fitted")
        
        forecast = self.fitted_model.get_forecast(steps=steps)
        preds = forecast.predicted_mean.values
        conf_int = forecast.conf_int(alpha=0.05).values
        
        lower = conf_int[:, 0]
        upper = conf_int[:, 1]
        
        return preds, lower, upper


class XGBoostForecaster(ForecastModel):
    """XGBoost-based forecasting with lag features."""
    
    def __init__(self, n_lags: int = 12, n_estimators: int = 80, max_depth: int = 4):
        super().__init__("XGBoost")
        self.n_lags = n_lags
        self.model = xgb.XGBRegressor(
            n_estimators=n_estimators,
            max_depth=max_depth,
            learning_rate=0.06,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            n_jobs=1,
        )
        self.feature_names: List[str] = []
    
    def _create_features(self, series: pd.Series) -> Tuple[pd.DataFrame, pd.Series]:
        """Create lag features for time series."""
        df = pd.DataFrame({"value": series.values}, index=series.index)
        
        # Lag features
        for lag in range(1, self.n_lags + 1):
            df[f"lag_{lag}"] = df["value"].shift(lag)
        
        # Rolling statistics
        for window in [3, 6, 12]:
            df[f"rolling_mean_{window}"] = df["value"].rolling(window).mean().shift(1)
            df[f"rolling_std_{window}"] = df["value"].rolling(window).std().shift(1)
        
        # Time features
        df["month"] = df.index.month
        df["quarter"] = df.index.quarter
        df["year"] = df.index.year
        
        # Cyclical encoding
        df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
        df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
        
        # Drop NaN
        df = df.dropna()
        
        X = df.drop(columns=["value"])
        y = df["value"]
        self.feature_names = X.columns.tolist()
        
        return X, y
    
    def fit(self, series: pd.Series) -> None:
        super().fit(series)
        
        series_clean = series.interpolate(method="time").ffill().bfill()
        X, y = self._create_features(series_clean)
        
        if len(X) < 10:
            raise ValueError("Insufficient data for XGBoost")
        
        self.model.fit(X, y)
    
    def predict(self, steps: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        if not self.is_fitted:
            raise ValueError("Model not fitted")
        
        # Iterative forecasting
        series_extended = self.train_data.copy()
        preds = []
        
        for _ in range(steps):
            # Create features for last point
            temp_series = pd.Series(series_extended.values, index=series_extended.index)
            X, _ = self._create_features(temp_series)
            
            if len(X) == 0:
                pred = series_extended.iloc[-1]
            else:
                pred = self.model.predict(X.iloc[[-1]])[0]
            
            preds.append(pred)
            
            # Add prediction to series for next step
            next_idx = series_extended.index[-1] + pd.DateOffset(months=1)
            series_extended = pd.concat([series_extended, pd.Series([pred], index=[next_idx])])
        
        preds = np.array(preds)
        
        # Estimate uncertainty using residual bootstrap
        train_X, train_y = self._create_features(self.train_data.interpolate(method="time").ffill().bfill())
        train_preds = self.model.predict(train_X)
        residuals = train_y.values - train_preds
        residual_std = np.std(residuals)
        
        # Prediction intervals grow with horizon
        lower = preds - 1.96 * residual_std * np.sqrt(np.arange(1, steps + 1))
        upper = preds + 1.96 * residual_std * np.sqrt(np.arange(1, steps + 1))
        
        return preds, lower, upper


class EnsembleForecaster(ForecastModel):
    """Ensemble of multiple models with weighted averaging."""
    
    def __init__(self, models: Optional[List[ForecastModel]] = None):
        super().__init__("Ensemble")
        self.models = models or [
            SARIMAModel(),
            XGBoostForecaster(),
        ]
        self.weights: Optional[np.ndarray] = None
    
    def fit(self, series: pd.Series) -> None:
        super().fit(series)
        
        # Fit all models and compute weights based on backtest performance
        test_size = min(12, len(series) // 4)
        if test_size < 6:
            test_size = 6
        
        scores = []
        for model in self.models:
            try:
                result = model.backtest(series, test_size)
                if not np.isnan(result["mae"]):
                    scores.append(1.0 / (result["mae"] + 1e-6))
                else:
                    scores.append(0.0)
            except Exception as e:
                logger.warning(f"Model {model.name} backtest failed: {e}")
                scores.append(0.0)
        
        scores = np.array(scores)
        if scores.sum() > 0:
            self.weights = scores / scores.sum()
        else:
            self.weights = np.ones(len(self.models)) / len(self.models)
        
        # Fit all models on full data
        for model in self.models:
            try:
                model.fit(series)
            except Exception as e:
                logger.warning(f"Model {model.name} fit failed: {e}")
    
    def predict(self, steps: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        if not self.is_fitted:
            raise ValueError("Model not fitted")
        
        all_preds = []
        all_lower = []
        all_upper = []
        
        for i, model in enumerate(self.models):
            try:
                preds, lower, upper = model.predict(steps)
                all_preds.append(preds * self.weights[i])
                all_lower.append(lower * self.weights[i])
                all_upper.append(upper * self.weights[i])
            except Exception as e:
                logger.warning(f"Model {model.name} prediction failed: {e}")
        
        if not all_preds:
            raise ValueError("All models failed")
        
        # Weighted average
        ensemble_preds = np.sum(all_preds, axis=0)
        ensemble_lower = np.sum(all_lower, axis=0)
        ensemble_upper = np.sum(all_upper, axis=0)
        
        return ensemble_preds, ensemble_lower, ensemble_upper


class ForecastService:
    """Main forecasting service."""
    
    def __init__(self):
        self.models = {
            "sarima": SARIMAModel(
                order=tuple(settings.forecast.sarima_order),
                seasonal_order=tuple(settings.forecast.sarima_seasonal_order),
            ),
            "xgboost": XGBoostForecaster(),
            "ensemble": EnsembleForecaster(),
        }
        self.cache: Dict[str, ForecastResult] = {}

    def _create_model(self, model_name: str) -> ForecastModel:
        """Create a fresh model instance to avoid cross-request state mutation."""
        if model_name == "sarima":
            return SARIMAModel(
                order=tuple(settings.forecast.sarima_order),
                seasonal_order=tuple(settings.forecast.sarima_seasonal_order),
            )
        if model_name == "xgboost":
            return XGBoostForecaster()
        return EnsembleForecaster()
    
    def forecast_parameter(
        self,
        series: pd.Series,
        parameter: str,
        unit: str,
        horizon_months: int = 12,
        model_name: str = "ensemble",
        backtest: bool = True,
    ) -> ForecastResult:
        """Forecast a single parameter time series."""
        
        # Prepare series
        series = series.copy()
        series.index = pd.to_datetime(series.index)
        series = series.sort_index()
        series = series[~series.index.duplicated(keep="first")]
        
        # Resample to monthly start if needed
        if series.index.freq is None or series.index.freqstr != "MS":
            series = series.resample("MS").mean()
        series = series.interpolate(method="time").ffill().bfill()
        
        # Drop any remaining NaN values
        series = series.dropna()
        
        if len(series) < settings.data.min_forecast_points:
            return ForecastResult(
                waterbody_id="unknown",
                parameter=parameter,
                unit=unit,
                horizon_months=horizon_months,
                points=[],
                model_used=model_name,
                confidence=ConfidenceLevel.INSUFFICIENT,
                warning=f"Insufficient data: {len(series)} points (minimum {settings.data.min_forecast_points})",
                tier=DataTier.MODELLED,
            )
        
        # Select fresh model instance
        model = self._create_model(model_name)
        
        # Backtest
        backtest_mae = backtest_rmse = None
        if backtest:
            test_years = settings.forecast.backtest_years
            test_size = test_years * 12
            if len(series) > test_size + 12:
                bt_result = model.backtest(series, test_size)
                if not np.isnan(bt_result["mae"]):
                    backtest_mae = float(bt_result["mae"])
                    backtest_rmse = float(bt_result["rmse"])
        
        # Fit and predict
        try:
            model.fit(series)
            preds, lower, upper = model.predict(horizon_months)
        except Exception as e:
            logger.error(f"Forecast failed for {parameter}: {e}")
            return ForecastResult(
                waterbody_id="unknown",
                parameter=parameter,
                unit=unit,
                horizon_months=horizon_months,
                points=[],
                model_used=model_name,
                confidence=ConfidenceLevel.LOW,
                warning=f"Forecast failed: {str(e)}",
                tier=DataTier.MODELLED,
            )
        
        # Create forecast points (compute 80% CI from 95% CI z-ratio 1.2816/1.96)
        last_date = series.index[-1]
        forecast_dates = pd.date_range(
            last_date + pd.DateOffset(months=1),
            periods=horizon_months,
            freq="MS",
        )
        
        z_ratio = 1.2816 / 1.96
        points = []
        for date, pred, low95, up95 in zip(forecast_dates, preds, lower, upper):
            pred_val = float(pred)
            low95_val = float(low95)
            up95_val = float(up95)
            half_80 = ((up95_val - low95_val) / 2.0) * z_ratio
            points.append(
                ForecastPoint(
                    timestamp=date,
                    value=pred_val,
                    lower_80=pred_val - half_80,
                    upper_80=pred_val + half_80,
                    lower_95=low95_val,
                    upper_95=up95_val,
                    model=model_name,
                )
            )
        
        # Compute in-sample metrics safely without rolling forward past end
        mae = float(backtest_mae) if backtest_mae is not None else float(np.std(series.values) * 0.5)
        rmse = float(backtest_rmse) if backtest_rmse is not None else float(np.std(series.values) * 0.6)
        if isinstance(model, SARIMAModel) and model.fitted_model is not None:
            fitted_vals = model.fitted_model.fittedvalues
            mae = float(mean_absolute_error(series.values, fitted_vals[:len(series)]))
            rmse = float(np.sqrt(mean_squared_error(series.values, fitted_vals[:len(series)])))
        
        # Confidence based on data length and backtest performance
        confidence = self._compute_confidence(len(series), backtest_mae, mae)
        
        return ForecastResult(
            waterbody_id="unknown",  # Set by caller
            parameter=parameter,
            unit=unit,
            horizon_months=horizon_months,
            points=points,
            model_used=model_name,
            mae=mae,
            rmse=rmse,
            backtest_mae=backtest_mae,
            backtest_rmse=backtest_rmse,
            confidence=confidence,
            tier=DataTier.MODELLED,
        )
    
    def _compute_confidence(
        self,
        n_points: int,
        backtest_mae: Optional[float],
        in_sample_mae: float,
    ) -> ConfidenceLevel:
        """Compute confidence level."""
        # Base confidence on data amount
        if n_points >= 60:
            base = ConfidenceLevel.HIGH
        elif n_points >= 36:
            base = ConfidenceLevel.MEDIUM
        elif n_points >= 24:
            base = ConfidenceLevel.LOW
        else:
            base = ConfidenceLevel.INSUFFICIENT
        
        # Adjust based on backtest performance
        if backtest_mae is not None and in_sample_mae > 0:
            ratio = backtest_mae / in_sample_mae
            if ratio > 2.0:  # Much worse out of sample
                if base == ConfidenceLevel.HIGH:
                    return ConfidenceLevel.MEDIUM
                elif base == ConfidenceLevel.MEDIUM:
                    return ConfidenceLevel.LOW
                elif base == ConfidenceLevel.LOW:
                    return ConfidenceLevel.INSUFFICIENT
        
        return base
    
    def forecast_waterbody(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        parameters: Optional[List[str]] = None,
        horizon_months: int = 12,
        model_name: str = "ensemble",
    ) -> List[ForecastResult]:
        """Forecast all parameters for a waterbody."""
        waterbody_data = records_df[records_df["waterbody_id"] == waterbody_id].copy()
        
        if parameters is None:
            preferred = ["ph", "bod", "nitrate", "fluoride", "dissolved_oxygen", "turbidity"]
            available = waterbody_data["parameter"].unique().tolist()
            selected = [p for p in preferred if p in available]
            parameters = selected if selected else available[:6]
        
        results = []
        for param in parameters:
            param_data = waterbody_data[waterbody_data["parameter"] == param].copy()
            if len(param_data) < 12:
                continue
            
            # Create time series
            param_data["timestamp"] = pd.to_datetime(param_data["timestamp"])
            param_series = param_data.set_index("timestamp")["value"].sort_index()
            param_series = param_series.resample("MS").mean().interpolate(method="time").ffill().bfill()
            
            unit = waterbody_data[waterbody_data["parameter"] == param]["unit"].iloc[0]
            
            result = self.forecast_parameter(
                param_series, param, unit, horizon_months, model_name
            )
            result.waterbody_id = waterbody_id
            results.append(result)
        
        return results