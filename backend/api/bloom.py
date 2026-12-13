"""
Bloom risk API routes for AquaTwin v2.
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import BloomRiskResult

router = APIRouter(prefix="", tags=["bloom"])


def get_data_service(request: Request):
    return request.app.state.data_service


def get_bloom_service(request: Request):
    return request.app.state.bloom_service


@router.get("/{waterbody_id}", response_model=BloomRiskResult)
async def get_bloom_risk(
    request: Request,
    waterbody_id: str,
    forecast_days: int = Query(14, ge=1, le=30, description="Forecast horizon in days"),
):
    """Get algal bloom risk prediction for a waterbody."""
    data_service = get_data_service(request)
    bloom_service = get_bloom_service(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    try:
        result = bloom_service.predict_bloom_risk(
            waterbody_id=waterbody_id,
            records_df=data_service.records_df,
            satellite_df=pd.DataFrame(),  # Would be fetched from satellite service
            forecast_days=forecast_days,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bloom prediction failed: {str(e)}")


import pandas as pd