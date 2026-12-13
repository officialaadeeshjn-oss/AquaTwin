"""
Anomaly detection and pollution source API routes for AquaTwin v2.
"""
from __future__ import annotations

from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import AnomalyDetectionResult, SourceHintResult

router = APIRouter(prefix="", tags=["anomalies"])


def get_data_service(request: Request):
    return request.app.state.data_service


def get_anomaly_service(request: Request):
    return request.app.state.anomaly_service


def get_analysis_service(request: Request):
    return request.app.state.analysis_service


@router.get("/{waterbody_id}", response_model=AnomalyDetectionResult)
async def detect_anomalies(
    request: Request,
    waterbody_id: str,
    lookback_months: int = Query(6, ge=1, le=84),
):
    """Detect anomalies and change points for a waterbody."""
    data_service = get_data_service(request)
    anomaly_service = get_anomaly_service(request)

    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")

    try:
        return anomaly_service.detect_waterbody_anomalies(
            waterbody_id=waterbody_id,
            records_df=data_service.records_df,
            lookback_months=lookback_months,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Anomaly detection failed: {str(e)}")


@router.get("/{waterbody_id}/sources", response_model=SourceHintResult)
async def get_pollution_sources(
    request: Request,
    waterbody_id: str,
):
    """Identify probable pollution sources for a waterbody."""
    data_service = get_data_service(request)
    analysis_service = get_analysis_service(request)

    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")

    try:
        return analysis_service.get_source_hints(waterbody_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Source identification failed: {str(e)}")
