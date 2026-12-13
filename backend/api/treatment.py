"""
Treatment API routes for AquaTwin v2.
Adsorbent ranking, dose estimation, cost calculation.
"""
from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Query, HTTPException, Request

from backend.schemas import TreatmentDesign

router = APIRouter(prefix="", tags=["treatment"])


def get_data_service(request: Request):
    return request.app.state.data_service


def get_treatment_service(request: Request):
    return request.app.state.treatment_service


@router.get("/{waterbody_id}/design", response_model=TreatmentDesign)
async def design_treatment(
    request: Request,
    waterbody_id: str,
    contaminant: str = Query(..., description="Target contaminant to treat"),
    concentration: Optional[float] = Query(None, description="Current concentration (mg/L), defaults to latest"),
):
    """Design treatment for a specific contaminant at a waterbody."""
    data_service = get_data_service(request)
    treatment_service = get_treatment_service(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    # Get concentration if not provided
    if concentration is None:
        records = data_service.get_records(waterbody_id, contaminant)
        if not records:
            raise HTTPException(
                status_code=404, 
                detail=f"No data for contaminant {contaminant} at waterbody {waterbody_id}"
            )
        concentration = records[-1].value
        unit = records[-1].unit
        if unit == "µg/L":
            concentration = concentration / 1000
    else:
        unit = "mg/L"
    
    try:
        result = treatment_service.design_treatment(
            waterbody_id=waterbody_id,
            target_contaminant=contaminant,
            initial_concentration=concentration,
            unit=unit,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Treatment design failed: {str(e)}")


@router.get("/{waterbody_id}/adsorbents/ranking")
async def rank_adsorbents(
    request: Request,
    waterbody_id: str,
    contaminant: str = Query(..., description="Target contaminant"),
):
    """Rank adsorbents by binding energy for a contaminant."""
    treatment_service = get_treatment_service(request)
    
    try:
        ranked = treatment_service.binding_calc.rank_adsorbents_for_contaminant(contaminant)
        return {
            "contaminant": contaminant,
            "ranking": ranked,
            "note": "Binding energies computed with xtb (GFN2-xTB) or estimated from literature.",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ranking failed: {str(e)}")


@router.get("/{waterbody_id}/cost-estimate")
async def estimate_treatment_cost(
    request: Request,
    waterbody_id: str,
    contaminant: str = Query(...),
    volume_liters: float = Query(1000, description="Volume to treat in liters"),
    concentration: Optional[float] = Query(None),
):
    """Estimate treatment cost for a given volume."""
    data_service = get_data_service(request)
    treatment_service = get_treatment_service(request)
    
    if concentration is None:
        records = data_service.get_records(waterbody_id, contaminant)
        if not records:
            raise HTTPException(status_code=404, detail=f"No data for {contaminant}")
        concentration = records[-1].value
        unit = records[-1].unit
        if unit == "µg/L":
            concentration = concentration / 1000
    else:
        unit = "mg/L"
    
    # Get design
    design = treatment_service.design_treatment(
        waterbody_id=waterbody_id,
        target_contaminant=contaminant,
        initial_concentration=concentration,
        unit=unit,
    )
    
    # Scale cost to requested volume
    recommended = design["recommended"]
    dose = design["dose_mg_per_L"]
    base_cost = design["cost_per_1000L"]
    
    scaled_cost = base_cost * (volume_liters / 1000)
    
    return {
        "waterbody_id": waterbody_id,
        "contaminant": contaminant,
        "volume_liters": volume_liters,
        "recommended_adsorbent": recommended,
        "dose_mg_per_L": dose,
        "total_adsorbent_kg": round(dose * volume_liters / 1e6, 3),
        "estimated_cost_INR": round(scaled_cost, 2),
        "cost_per_1000L_INR": round(base_cost, 2),
        "confidence": design["confidence"],
        "limitations": design["limitations"],
    }