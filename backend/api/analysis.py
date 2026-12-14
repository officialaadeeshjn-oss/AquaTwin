"""
Analysis API routes for AquaTwin v2.
Usability verdict, contaminant report, geochemical explanation.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Literal
from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import (
    UsabilityResult, ContaminantReport, GeochemExplanation,
    WQIResult, RankingResult, AnomalyDetectionResult, SourceHintResult, PinReportResponse
)

router = APIRouter(prefix="", tags=["analysis"])

WQIMethod = Literal["arithmetic", "ccme"]


def get_data_service(request: Request):
    return request.app.state.data_service


def get_analysis_service(request: Request):
    return request.app.state.analysis_service


def get_wqi_service(request: Request):
    return request.app.state.wqi_service


def get_anomaly_service(request: Request):
    return request.app.state.anomaly_service


def get_pin_report_service(request: Request):
    return request.app.state.pin_report_service


@router.get("/standards")
async def get_judgment_standards():
    """Return regulatory limits (Drinking, Bathing, Irrigation, Fishing) used to judge water usability."""
    from backend.config import settings
    return settings.standards.model_dump()


@router.get("/wqi-directory")
async def get_wqi_directory(
    request: Request,
    lat: float = Query(12.9716, description="Reference latitude (default Bengaluru)"),
    lng: float = Query(77.5946, description="Reference longitude (default Bengaluru)"),
    years: int = Query(5, ge=1, le=10),
    search: Optional[str] = Query(None, description="Filter by name, state, district, or source"),
    water_body_type: Optional[str] = Query(None, description="Filter: all, surface, borewell, lake, river, reservoir"),
    include_internet: bool = Query(True, description="Include live OSM/WQP internet water bodies near reference coordinates"),
):
    """Get comprehensive 5-year WQI directory across all India stations, borewells, and live internet sites."""
    pin_service = get_pin_report_service(request)
    try:
        return pin_service.get_wqi_directory(
            lat=lat,
            lng=lng,
            years=years,
            search=search,
            water_body_type=water_body_type,
            include_internet=include_internet,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"WQI directory failed: {str(e)}")


@router.get("/pin-report", response_model=PinReportResponse)
async def get_pin_report(
    request: Request,
    lat: float = Query(..., description="Pinned latitude"),
    lng: float = Query(..., description="Pinned longitude"),
    years: int = Query(5, ge=1, le=10, description="Reference window in years (default 5)"),
    radius_km: float = Query(25.0, ge=1.0, le=100.0),
    waterbody_id: Optional[str] = Query(None, description="Optional explicit waterbody ID at pin"),
    prefer_type: Optional[str] = Query(None, description="Optional type hint e.g. borewell, lake, river"),
):
    """Complete 5-year report for a dropped pin referencing all water bodies, borewells, and live internet sources."""
    pin_service = get_pin_report_service(request)
    try:
        return pin_service.build_pin_report(
            lat=lat,
            lng=lng,
            years=years,
            radius_km=radius_km,
            waterbody_id=waterbody_id,
            prefer_type=prefer_type,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Pin report failed: {str(e)}")


@router.get("/ranking/district/{state}/{district}", response_model=RankingResult)
async def rank_district(
    request: Request,
    state: str,
    district: str,
    method: WQIMethod = Query("arithmetic"),
):
    """Rank waterbodies in a district by WQI."""
    wqi_service = get_wqi_service(request)
    data_service = get_data_service(request)
    
    try:
        rankings = wqi_service.rank_by_region(
            data_service.records_df,
            data_service.waterbodies_gdf,
            "district",
            district,
            method,
        )
        return RankingResult(
            region=f"{district}, {state}",
            region_type="district",
            rankings=rankings,
            generated_at=datetime.now(),
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ranking failed: {str(e)}")


@router.get("/ranking/state/{state}", response_model=RankingResult)
async def rank_state(
    request: Request,
    state: str,
    method: WQIMethod = Query("arithmetic"),
):
    """Rank waterbodies in a state by WQI."""
    wqi_service = get_wqi_service(request)
    data_service = get_data_service(request)
    
    try:
        rankings = wqi_service.rank_by_region(
            data_service.records_df,
            data_service.waterbodies_gdf,
            "state",
            state,
            method,
        )
        return RankingResult(
            region=state,
            region_type="state",
            rankings=rankings,
            generated_at=datetime.now(),
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ranking failed: {str(e)}")


@router.get("/ranking/station/{waterbody_id}/wqi", response_model=WQIResult)
async def get_station_wqi(
    request: Request,
    waterbody_id: str,
    method: WQIMethod = Query("arithmetic"),
):
    """Get Water Quality Index for a waterbody (station ranking alias)."""
    return await get_wqi(request, waterbody_id, method)


@router.get("/{waterbody_id}/verdict", response_model=UsabilityResult)
async def get_usability_verdict(
    request: Request,
    waterbody_id: str,
    years: int = Query(7, ge=1, le=10, description="Years of history to analyze"),
):
    """Get usability verdict for a waterbody."""
    analysis_service = get_analysis_service(request)
    
    try:
        result = analysis_service.get_usability_verdict(waterbody_id, years)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@router.get("/{waterbody_id}/contaminants", response_model=ContaminantReport)
async def get_contaminant_report(
    request: Request,
    waterbody_id: str,
    years: int = Query(7, ge=1, le=10),
):
    """Get detailed contaminant report with exceedances and seasonal patterns."""
    analysis_service = get_analysis_service(request)
    
    try:
        result = analysis_service.get_contaminant_report(waterbody_id, years)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(e)}")


@router.get("/{waterbody_id}/geochem", response_model=GeochemExplanation)
async def get_geochemical_explanation(
    request: Request,
    waterbody_id: str,
    latest_only: bool = Query(True, description="Use only latest measurements"),
):
    """Get geochemical explanation: speciation, saturation indices, pH/redox effects."""
    analysis_service = get_analysis_service(request)
    
    try:
        result = analysis_service.get_geochemical_explanation(waterbody_id, latest_only)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Geochemical analysis failed: {str(e)}")


@router.get("/{waterbody_id}/wqi", response_model=WQIResult)
async def get_wqi(
    request: Request,
    waterbody_id: str,
    method: WQIMethod = Query("arithmetic"),
):
    """Get Water Quality Index for a waterbody."""
    wqi_service = get_wqi_service(request)
    data_service = get_data_service(request)
    
    try:
        result = wqi_service.compute_waterbody_wqi(waterbody_id, data_service.records_df, method)
        if result:
            result["waterbody_id"] = waterbody_id
            return result
        raise HTTPException(status_code=404, detail="Insufficient data for WQI computation")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"WQI computation failed: {str(e)}")


@router.get("/{waterbody_id}/anomalies", response_model=AnomalyDetectionResult)
async def get_anomalies(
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
    """Identify probable pollution sources via basin peer comparison and contaminant signatures."""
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