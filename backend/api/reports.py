"""
Reports API routes for AquaTwin v2.
PDF/HTML report generation.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional, Literal
from pathlib import Path

from fastapi import APIRouter, Query, HTTPException, Request, BackgroundTasks
from fastapi.responses import FileResponse

from backend.schemas import ReportRequest, ReportResponse
from backend.services.data_service import DataService

router = APIRouter(prefix="", tags=["reports"])


def get_data_service(request: Request) -> DataService:
    return request.app.state.data_service


def get_report_generator(request: Request):
    # Lazy import to avoid WeasyPrint GTK dependency at module load
    from backend.reports.generator import ReportGenerator
    return request.app.state.report_generator


@router.post("/generate", response_model=ReportResponse)
async def generate_report(
    request: Request,
    background_tasks: BackgroundTasks,
    report_request: ReportRequest,
):
    """Generate a comprehensive PDF/HTML report for a waterbody."""
    data_service = get_data_service(request)
    report_generator = get_report_generator(request)
    
    waterbody = data_service.get_waterbody(report_request.waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {report_request.waterbody_id} not found")
    
    report_id = str(uuid.uuid4())[:8]
    output_dir = Path("reports/output")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    output_path = output_dir / f"aquatwin_report_{report_request.waterbody_id}_{report_id}.{report_request.format}"
    
    # Generate report in background
    background_tasks.add_task(
        report_generator.generate,
        waterbody_id=report_request.waterbody_id,
        data_service=data_service,
        output_path=str(output_path),
        format=report_request.format,
        include_forecast=report_request.include_forecast,
        include_treatment=report_request.include_treatment,
        include_health=report_request.include_health,
        include_geochem=report_request.include_geochem,
        include_anomalies=report_request.include_anomalies,
        include_bloom=report_request.include_bloom,
        include_whatif=report_request.include_whatif,
    )
    
    return ReportResponse(
        report_id=report_id,
        waterbody_id=report_request.waterbody_id,
        generated_at=datetime.now(),
        download_url=f"/api/v1/reports/download/{report_id}",
        size_bytes=0,
    )


@router.get("/status/{report_id}")
async def get_report_status(report_id: str):
    """Check if a background report generation task has completed."""
    output_dir = Path("reports/output")
    files = list(output_dir.glob(f"*{report_id}*"))
    if not files:
        raise HTTPException(status_code=404, detail="Report still generating or not found")
    file_path = files[0]
    return {
        "report_id": report_id,
        "status": "ready",
        "filename": file_path.name,
        "size_bytes": file_path.stat().st_size,
        "download_url": f"/api/v1/reports/download/{report_id}",
    }


@router.get("/download/{report_id}")
async def download_report(
    request: Request,
    report_id: str,
):
    """Download a generated report."""
    output_dir = Path("reports/output")
    
    # Find file with this report_id
    files = list(output_dir.glob(f"*{report_id}*"))
    if not files:
        raise HTTPException(status_code=404, detail="Report not found")
    
    file_path = files[0]
    return FileResponse(
        path=str(file_path),
        filename=file_path.name,
        media_type="application/pdf" if file_path.suffix == ".pdf" else "text/html",
    )


@router.get("/pin/preview")
async def preview_pin_report(
    request: Request,
    lat: float = Query(...),
    lng: float = Query(...),
    years: int = Query(5, ge=1, le=10),
    waterbody_id: Optional[str] = Query(None),
    prefer_type: Optional[str] = Query(None),
):
    """Preview complete 5-year HTML report for a dropped map pin."""
    pin_service = request.app.state.pin_report_service
    report = pin_service.build_pin_report(
        lat=lat, lng=lng, years=years, waterbody_id=waterbody_id, prefer_type=prefer_type
    )
    html = pin_service.render_pin_html(report)
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=html)


@router.get("/pin/download")
async def download_pin_report(
    request: Request,
    lat: float = Query(...),
    lng: float = Query(...),
    years: int = Query(5, ge=1, le=10),
    waterbody_id: Optional[str] = Query(None),
    prefer_type: Optional[str] = Query(None),
):
    """Generate and download complete 5-year PDF report for a dropped map pin."""
    pin_service = request.app.state.pin_report_service
    report = pin_service.build_pin_report(
        lat=lat, lng=lng, years=years, waterbody_id=waterbody_id, prefer_type=prefer_type
    )
    output_dir = Path("reports/output")
    output_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = output_dir / f"aquatwin_pin_5yr_{lat:.4f}_{lng:.4f}_{uuid.uuid4().hex[:6]}.pdf"
    pin_service.render_pin_pdf(report, pdf_path)
    return FileResponse(
        path=str(pdf_path),
        filename=pdf_path.name,
        media_type="application/pdf",
    )


@router.get("/{waterbody_id}/preview")
async def preview_report(
    request: Request,
    waterbody_id: str,
    format: Literal["html", "pdf"] = Query("html"),
):
    """Generate and return a quick preview report."""
    data_service = get_data_service(request)
    report_generator = get_report_generator(request)
    
    waterbody = data_service.get_waterbody(waterbody_id)
    if not waterbody:
        raise HTTPException(status_code=404, detail=f"Waterbody {waterbody_id} not found")
    
    try:
        if format == "html":
            html_content = report_generator.generate_html_preview(
                waterbody_id=waterbody_id,
                data_service=data_service,
            )
            from fastapi.responses import HTMLResponse
            return HTMLResponse(content=html_content)
        else:
            output_dir = Path("reports/output")
            output_dir.mkdir(parents=True, exist_ok=True)
            preview_path = output_dir / f"preview_{waterbody_id}.pdf"
            report_generator.generate(
                waterbody_id=waterbody_id,
                data_service=data_service,
                output_path=str(preview_path),
                format="pdf",
            )
            return FileResponse(
                path=str(preview_path),
                filename=preview_path.name,
                media_type="application/pdf",
            )
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Preview generation failed: {str(e)}")