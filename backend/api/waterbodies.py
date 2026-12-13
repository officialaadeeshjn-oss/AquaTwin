"""
Waterbodies API routes for AquaTwin v2.
"""
from __future__ import annotations

from typing import Optional, List
from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import (
    WaterBodyListResponse, WaterBody, WaterBodyType,
    NearbyWaterBodiesResult, ReverseGeocodeResult, SearchResult, SearchRequest
)

router = APIRouter(prefix="", tags=["waterbodies"])


def get_data_service(request: Request):
    return request.app.state.data_service


@router.get("", response_model=WaterBodyListResponse)
async def list_waterbodies(
    request: Request,
    min_lon: Optional[float] = Query(None, description="Minimum longitude"),
    min_lat: Optional[float] = Query(None, description="Minimum latitude"),
    max_lon: Optional[float] = Query(None, description="Maximum longitude"),
    max_lat: Optional[float] = Query(None, description="Maximum latitude"),
    water_body_type: Optional[WaterBodyType] = Query(None),
    state: Optional[str] = Query(None),
    district: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    """List waterbodies with optional spatial/temporal filters."""
    data_service = get_data_service(request)
    
    bounds = None
    if all(v is not None for v in [min_lon, min_lat, max_lon, max_lat]):
        bounds = (min_lon, min_lat, max_lon, max_lat)
    
    result = data_service.get_waterbodies(
        bounds=bounds,
        water_body_type=water_body_type,
        state=state,
        district=district,
        limit=limit,
    )
    return result


@router.get("/nearby", response_model=NearbyWaterBodiesResult)
async def get_nearby_waterbodies(
    request: Request,
    lat: float = Query(..., description="Latitude"),
    lng: float = Query(..., description="Longitude"),
    max_distance_km: float = Query(25, ge=1, le=100, description="Maximum distance in km"),
):
    """Find waterbodies near a point (reverse geocoded)."""
    data_service = get_data_service(request)
    
    result = data_service.find_nearby_waterbodies(lat, lng, max_distance_km)
    return result


@router.post("/search", response_model=SearchResult)
async def search_waterbodies(
    request: Request,
    search_request: SearchRequest,
):
    """Search waterbodies by query and/or location."""
    data_service = get_data_service(request)
    
    result = data_service.search_waterbodies(search_request)
    return result


@router.get("/{waterbody_id}", response_model=WaterBody)
async def get_waterbody(
    request: Request,
    waterbody_id: str,
):
    """Get detailed information for a specific waterbody."""
    data_service = get_data_service(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    return waterbody


@router.get("/{waterbody_id}/parameters")
async def get_waterbody_parameters(
    request: Request,
    waterbody_id: str,
):
    """Get available parameters for a waterbody."""
    data_service = get_data_service(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    return {
        "waterbody_id": waterbody_id,
        "parameters": waterbody.parameters_available,
        "record_count": waterbody.record_count,
        "data_start_year": waterbody.data_start_year,
        "data_end_year": waterbody.data_end_year,
    }


@router.get("/{waterbody_id}/satellite")
async def get_satellite_data(
    request: Request,
    waterbody_id: str,
    years: int = Query(7, ge=1, le=10),
):
    """Get satellite-derived water quality indices."""
    data_service = get_data_service(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    try:
        df = data_service.get_satellite_data(waterbody_id)
        return {
            "waterbody_id": waterbody_id,
            "data_points": len(df),
            "indices": df.to_dict(orient="records"),
            "summary": {
                "mean_ndwi": float(df["ndwi"].mean()) if len(df) > 0 else None,
                "mean_turbidity_index": float(df["turbidity_index"].mean()) if len(df) > 0 else None,
                "mean_chlorophyll_index": float(df["chlorophyll_index"].mean()) if len(df) > 0 else None,
            },
            "limitation": "Satellite only detects color-related properties (turbidity, algae, dyes). Invisible contaminants (arsenic, fluoride, nitrate) require ground monitoring data.",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Satellite data retrieval failed: {str(e)}")