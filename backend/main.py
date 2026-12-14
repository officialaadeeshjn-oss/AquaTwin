"""
AquaTwin v2 Backend - FastAPI Application Entry Point
Mobile-first water body digital twin: past, present, future, treatment.
"""
from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.config import settings
from backend.api import waterbodies, analysis, forecast, treatment, health, bloom, whatif, reports, search, anomalies
from backend.utils.logging_setup import setup_logging

# Setup logging
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting AquaTwin v2 backend...")
    # Initialize services
    from backend.services.data_service import DataService
    from backend.services.analysis_service import AnalysisService
    from backend.models.forecast import ForecastService
    from backend.quantum.binding import TreatmentService
    from backend.models.health import HealthRiskService
    from backend.models.bloom import BloomRiskService
    from backend.models.whatif import WhatIfService
    from backend.models.wqi import WQIService
    from backend.models.anomaly import AnomalyService
    from backend.geochem.speciation import GeochemService
    # Lazy import to avoid WeasyPrint GTK dependency at module load
    from backend.reports.generator import ReportGenerator
    from backend.services.internet_water_service import InternetWaterService
    from backend.services.pin_report_service import PinReportService
    
    # Initialize data service first (others depend on it)
    data_service = DataService()
    app.state.data_service = data_service
    
    # Initialize other services with data_service
    app.state.analysis_service = AnalysisService(data_service)
    app.state.forecast_service = ForecastService()
    app.state.treatment_service = TreatmentService()
    app.state.health_service = HealthRiskService()
    app.state.bloom_service = BloomRiskService()
    app.state.whatif_service = WhatIfService(data_service.records_df)
    app.state.wqi_service = WQIService()
    app.state.anomaly_service = AnomalyService()
    app.state.report_generator = ReportGenerator()
    app.state.geochem_service = GeochemService()
    app.state.internet_service = InternetWaterService()
    app.state.pin_report_service = PinReportService(
        data_service=data_service,
        analysis_service=app.state.analysis_service,
        health_service=app.state.health_service,
        treatment_service=app.state.treatment_service,
        wqi_service=app.state.wqi_service,
        bloom_service=app.state.bloom_service,
        geochem_service=app.state.geochem_service,
        internet_service=app.state.internet_service,
    )
    app.state.pin_report_service.warm_cache(years=5)
    
    logger.info("Services initialized")
    yield
    logger.info("Shutting down AquaTwin v2 backend...")


app = FastAPI(
    title="AquaTwin v2 API",
    description="Mobile-first water body digital twin - past, present, future, treatment",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routes
app.include_router(waterbodies.router, prefix="/api/v1/waterbodies", tags=["waterbodies"])
app.include_router(analysis.router, prefix="/api/v1/analysis", tags=["analysis"])
app.include_router(forecast.router, prefix="/api/v1/forecast", tags=["forecast"])
app.include_router(treatment.router, prefix="/api/v1/treatment", tags=["treatment"])
app.include_router(health.router, prefix="/api/v1/health", tags=["health"])
app.include_router(bloom.router, prefix="/api/v1/bloom", tags=["bloom"])
app.include_router(whatif.router, prefix="/api/v1/whatif", tags=["whatif"])
app.include_router(reports.router, prefix="/api/v1/reports", tags=["reports"])
app.include_router(search.router, prefix="/api/v1/search", tags=["search"])
app.include_router(anomalies.router, prefix="/api/v1/anomalies", tags=["anomalies"])

# Health check
@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "AquaTwin v2", "version": "2.0.0"}

# Serve frontend
frontend_path = Path(__file__).parent.parent / "frontend"
if frontend_path.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_path)), name="static")
    
    @app.get("/")
    async def serve_frontend():
        return FileResponse(str(frontend_path / "index.html"))
    
    @app.get("/{path:path}")
    async def serve_spa(path: str):
        # SPA fallback - only for non-API paths
        if path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        file_path = frontend_path / path
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(frontend_path / "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.main:app",
        host=settings.api.host,
        port=settings.api.port,
        reload=settings.api.debug,
    )