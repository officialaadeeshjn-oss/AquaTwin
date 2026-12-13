"""
Forecast API routes for AquaTwin v2.
Time-series predictions with uncertainty bands.
"""
from __future__ import annotations

from typing import Optional, List, Literal
from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import ForecastResult, ForecastPoint, ConfidenceLevel

router = APIRouter(prefix="", tags=["forecast"])

ForecastModel = Literal["sarima", "xgboost", "ensemble"]


def get_data_service(request: Request):
    return request.app.state.data_service


def get_forecast_service(request: Request):
    return request.app.state.forecast_service


@router.get("/{waterbody_id}", response_model=List[ForecastResult])
async def forecast_waterbody(
    request: Request,
    waterbody_id: str,
    parameters: Optional[str] = Query(None, description="Comma-separated parameter names"),
    horizon_months: int = Query(12, ge=1, le=24, description="Forecast horizon in months"),
    model: ForecastModel = Query("ensemble"),
    backtest: bool = Query(True, description="Run backtest on last year"),
):
    """Forecast water quality parameters for a waterbody."""
    data_service = get_data_service(request)
    forecast_service = get_forecast_service(request)
    
    # Verify waterbody exists
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    param_list = None
    if parameters:
        param_list = [p.strip() for p in parameters.split(",")]
    
    try:
        results = forecast_service.forecast_waterbody(
            waterbody_id=waterbody_id,
            records_df=data_service.records_df,
            parameters=param_list,
            horizon_months=horizon_months,
            model_name=model,
        )
        return results
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Forecast failed: {str(e)}")


@router.get("/{waterbody_id}/validation")
async def get_forecast_validation(
    request: Request,
    waterbody_id: str,
    parameter: str = Query("ph", description="Parameter to validate"),
    test_years: int = Query(1, ge=1, le=3),
):
    """Get backtest validation metrics for a parameter forecast."""
    data_service = get_data_service(request)
    forecast_service = get_forecast_service(request)
    
    records = data_service.get_records(waterbody_id, parameter)
    if not records:
        raise HTTPException(status_code=404, detail=f"No data for parameter {parameter}")
    
    import pandas as pd
    df = pd.DataFrame([r.model_dump() for r in records])
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    series = df.set_index("timestamp")["value"].sort_index()
    series = series.resample("MS").mean().interpolate(method="time").ffill().bfill()
    
    if len(series) < 24:
        raise HTTPException(status_code=400, detail="Insufficient data for validation")
    
    test_size = test_years * 12
    train = series[:-test_size]
    test = series[-test_size:]
    
    # Test all models using fresh instances
    results = {}
    for model_name in ["sarima", "xgboost", "ensemble"]:
        model = forecast_service._create_model(model_name)
        try:
            bt_result = model.backtest(series, test_size)
            results[model_name] = bt_result
        except Exception as e:
            results[model_name] = {"error": str(e)}
    
    return {
        "waterbody_id": waterbody_id,
        "parameter": parameter,
        "test_period_months": test_size,
        "train_points": len(train),
        "test_points": len(test),
        "validation_results": results,
    }


@router.get("/{waterbody_id}/{parameter}", response_model=ForecastResult)
async def forecast_parameter(
    request: Request,
    waterbody_id: str,
    parameter: str,
    horizon_months: int = Query(12, ge=1, le=24),
    model: ForecastModel = Query("ensemble"),
    backtest: bool = Query(True),
):
    """Forecast a single parameter for a waterbody."""
    data_service = get_data_service(request)
    forecast_service = get_forecast_service(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    # Get parameter data
    records = data_service.get_records(waterbody_id, parameter)
    if not records:
        raise HTTPException(status_code=404, detail=f"No data for parameter {parameter} at waterbody {waterbody_id}")
    
    # Create time series
    import pandas as pd
    df = pd.DataFrame([r.model_dump() for r in records])
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    series = df.set_index("timestamp")["value"].sort_index()
    series = series.resample("MS").mean().interpolate(method="time").ffill().bfill()
    
    unit = records[0].unit if records else "mg/L"
    
    try:
        result = forecast_service.forecast_parameter(
            series=series,
            parameter=parameter,
            unit=unit,
            horizon_months=horizon_months,
            model_name=model,
            backtest=backtest,
        )
        result.waterbody_id = waterbody_id
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Forecast failed: {str(e)}")