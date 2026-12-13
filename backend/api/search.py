"""
Search API routes for AquaTwin v2.
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import SearchRequest, SearchResult

router = APIRouter(prefix="", tags=["search"])


def get_data_service(request: Request):
    return request.app.state.data_service


@router.get("", response_model=SearchResult)
async def search_waterbodies(
    request: Request,
    q: Optional[str] = Query(None, description="Search query"),
    lat: Optional[float] = Query(None, description="Latitude for location-based search"),
    lng: Optional[float] = Query(None, description="Longitude for location-based search"),
    radius_km: Optional[float] = Query(None, description="Search radius in km"),
    water_body_type: Optional[str] = Query(None, description="Filter by water body type"),
    limit: int = Query(10, ge=1, le=50, description="Maximum results"),
):
    """Search waterbodies by query and/or location."""
    data_service = get_data_service(request)
    
    search_request = SearchRequest(
        query=q or "",
        lat=lat,
        lng=lng,
        radius_km=radius_km,
        water_body_type=water_body_type,
        limit=limit,
    )
    
    result = data_service.search_waterbodies(search_request)
    return result


@router.post("", response_model=SearchResult)
async def search_waterbodies_post(
    request: Request,
    search_request: SearchRequest,
):
    """Search waterbodies via JSON request body."""
    data_service = get_data_service(request)
    return data_service.search_waterbodies(search_request)