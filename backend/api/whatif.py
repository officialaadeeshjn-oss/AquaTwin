"""
What-if scenario API routes for AquaTwin v2.
"""
from __future__ import annotations

from typing import Optional, List
from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import WhatIfScenario

router = APIRouter(prefix="", tags=["whatif"])


def get_data_service(request: Request):
    return request.app.state.data_service


def get_whatif_service(request: Request):
    return request.app.state.whatif_service


@router.get("/scenarios")
async def get_scenarios(
    request: Request,
):
    """Get available what-if scenarios."""
    whatif_service = get_whatif_service(request)
    return whatif_service.get_scenarios()


@router.get("/{waterbody_id}", response_model=WhatIfScenario)
async def run_scenario(
    request: Request,
    waterbody_id: str,
    scenario_id: str = Query(..., description="Scenario ID"),
    custom_multipliers: Optional[str] = Query(None, description="JSON string of custom parameter multipliers"),
):
    """Run a what-if scenario for a waterbody."""
    data_service = get_data_service(request)
    whatif_service = get_whatif_service(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    custom = None
    if custom_multipliers:
        import json
        try:
            custom = json.loads(custom_multipliers)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid JSON for custom_multipliers")
    
    try:
        result = whatif_service.run_scenario(
            waterbody_id=waterbody_id,
            scenario_id=scenario_id,
            records_df=data_service.records_df,
            custom_multipliers=custom,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"What-if scenario failed: {str(e)}")