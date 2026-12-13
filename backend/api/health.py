"""
Health risk API routes for AquaTwin v2.
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import HealthRiskAssessment

router = APIRouter(prefix="", tags=["health"])


def get_data_service(request: Request):
    return request.app.state.data_service


def get_health_service(request: Request):
    return request.app.state.health_service


@router.get("/{waterbody_id}", response_model=HealthRiskAssessment)
async def get_health_risk(
    request: Request,
    waterbody_id: str,
):
    """Get health risk assessment for a waterbody."""
    data_service = get_data_service(request)
    health_service = get_health_service(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    try:
        result = health_service.assess_waterbody(waterbody_id, data_service.records_df)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Health assessment failed: {str(e)}")


@router.get("/{waterbody_id}/summary")
async def get_health_summary(
    request: Request,
    waterbody_id: str,
):
    """Get summary of health risk assessment."""
    health_service = get_health_service(request)
    data_service = get_data_service(request)
    
    assessment = health_service.assess_waterbody(waterbody_id, data_service.records_df)
    summary = health_service.get_risk_summary(assessment)
    return summary