"""
Forecast Service module wrapper for AquaTwin v2.
Re-exports forecasting classes and ForecastService from backend.models.forecast.
"""
from backend.models.forecast import (
    EnsembleForecaster,
    ForecastModel,
    ForecastService,
    SARIMAModel,
    XGBoostForecaster,
)

__all__ = [
    "ForecastModel",
    "SARIMAModel",
    "XGBoostForecaster",
    "EnsembleForecaster",
    "ForecastService",
]
