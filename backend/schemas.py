"""
Pydantic schemas for AquaTwin v2 API requests and responses.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, ConfigDict, model_validator


class WaterBodyType(str, Enum):
    LAKE = "lake"
    RIVER = "river"
    RESERVOIR = "reservoir"
    GROUNDWATER = "groundwater"
    BOREWELL = "borewell"
    UNKNOWN = "unknown"


class UsabilityVerdict(str, Enum):
    DRINKING = "drinking"
    BATHING = "bathing"
    IRRIGATION = "irrigation"
    FISHING = "fishing"
    NOT_USABLE = "not_usable"


class DataTier(str, Enum):
    MEASURED = "measured"
    SATELLITE_DERIVED = "satellite_derived"
    INTERPOLATED = "interpolated"
    MODELLED = "modelled"
    ESTIMATED = "estimated"


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INSUFFICIENT = "insufficient"


class ParameterStatus(str, Enum):
    WITHIN_LIMIT = "within_limit"
    EXCEEDS_LIMIT = "exceeds_limit"
    NO_DATA = "no_data"
    INTERPOLATED = "interpolated"


class Season(str, Enum):
    PRE_MONSOON = "pre_monsoon"
    MONSOON = "monsoon"
    POST_MONSOON = "post_monsoon"
    WINTER = "winter"


class WaterBodyBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    name: str
    water_body_type: WaterBodyType
    latitude: float
    longitude: float
    state: str
    district: str
    basin: Optional[str] = None
    sub_basin: Optional[str] = None
    agency: Optional[str] = None
    is_active: bool = True
    area_sqkm: Optional[float] = None
    perimeter_km: Optional[float] = None


class WaterBody(WaterBodyBase):
    parameters_available: List[str] = []
    data_start_year: Optional[int] = None
    data_end_year: Optional[int] = None
    record_count: int = 0
    wqi: Optional[float] = None
    wqi_category: Optional[str] = None
    verdict: Optional[UsabilityVerdict] = None
    distance_km: Optional[float] = None


class WaterBodyListResponse(BaseModel):
    waterbodies: List[WaterBody]
    stations: List[WaterBody] = Field(default_factory=list)
    total: int
    bounds: Optional[Dict[str, float]] = None

    @model_validator(mode="after")
    def sync_stations_alias(self) -> "WaterBodyListResponse":
        if not self.stations and self.waterbodies:
            self.stations = self.waterbodies
        elif not self.waterbodies and self.stations:
            self.waterbodies = self.stations
        return self


class WaterQualityRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    waterbody_id: str
    parameter: str
    value: float
    unit: str
    timestamp: datetime
    tier: DataTier = DataTier.MEASURED
    confidence: float = 1.0
    source: str = "unknown"
    station_id: Optional[str] = None
    distance_km: Optional[float] = None


class ParameterSummary(BaseModel):
    parameter: str
    unit: str
    mean: float
    median: float
    min: float
    max: float
    std: float
    count: int
    exceedance_count: int
    exceedance_rate: float
    limit: Optional[float] = None
    limit_type: Optional[str] = None
    status: ParameterStatus
    confidence: float
    tier: DataTier
    seasonal_pattern: Optional[Dict[str, float]] = None
    trend: Optional[str] = None  # "increasing", "decreasing", "stable"
    trend_p_value: Optional[float] = None


class UsabilityResult(BaseModel):
    verdict: UsabilityVerdict
    confidence: ConfidenceLevel
    reasons: List[str]
    parameters_checked: int
    parameters_exceeding: int
    details: Dict[str, ParameterSummary]
    plain_language: str
    official_classification: Optional[str] = None
    matches_official: Optional[bool] = None


class ContaminantReport(BaseModel):
    waterbody_id: str
    period_years: int
    parameters: List[ParameterSummary]
    worst_contaminants: List[str]
    seasonal_summary: Dict[str, Dict[str, float]]
    trend_summary: Dict[str, str]


class SpeciationResult(BaseModel):
    parameter: str
    total_concentration: float
    unit: str
    species: Dict[str, float]
    dominant_species: str
    ph: float
    pe: float
    temperature: float
    tier: DataTier = DataTier.MODELLED


class SaturationIndexResult(BaseModel):
    mineral: str
    saturation_index: float
    status: str
    log_iap: float
    log_kt: float


class GeochemExplanation(BaseModel):
    waterbody_id: str
    timestamp: datetime
    speciation: List[SpeciationResult]
    saturation_indices: List[SaturationIndexResult]
    ph_effect: str
    redox_effect: str
    key_findings: List[str]
    confidence: ConfidenceLevel
    tier: DataTier


class ForecastPoint(BaseModel):
    timestamp: datetime
    value: float
    lower_80: float
    upper_80: float
    lower_95: float
    upper_95: float
    model: str


class ForecastResult(BaseModel):
    waterbody_id: str
    parameter: str
    unit: str
    horizon_months: int
    points: List[ForecastPoint]
    model_used: str
    mae: Optional[float] = None
    rmse: Optional[float] = None
    backtest_mae: Optional[float] = None
    backtest_rmse: Optional[float] = None
    confidence: ConfidenceLevel
    warning: Optional[str] = None
    tier: DataTier = DataTier.MODELLED


class UpstreamDownstreamComparison(BaseModel):
    waterbody_id: str
    upstream_ids: List[str]
    downstream_ids: List[str]
    parameter: str
    upstream_mean: float
    downstream_mean: float
    difference: float
    percent_change: float
    likely_sources: List[str]
    land_use_summary: Dict[str, float]


class SourceHintResult(BaseModel):
    waterbody_id: str
    comparisons: List[UpstreamDownstreamComparison]
    suspected_entry_points: List[Dict[str, Any]]
    confidence: ConfidenceLevel


class BindingEnergyResult(BaseModel):
    contaminant: str
    adsorbent: str
    binding_energy_kjmol: float
    binding_energy_ev: float
    distance_angstrom: float
    method: str
    confidence: ConfidenceLevel


class AdsorptionIsotherm(BaseModel):
    contaminant: str
    adsorbent: str
    qmax: float
    kl: float
    r_squared: float
    langmuir_params: Dict[str, float]


class KineticModel(BaseModel):
    contaminant: str
    adsorbent: str
    qe: float
    k2: float
    r_squared: float
    pseudo_second_order_params: Dict[str, float]


class TreatmentDesign(BaseModel):
    waterbody_id: str
    target_contaminant: str
    initial_concentration: float
    target_concentration: float
    ranked_adsorbents: List[Dict[str, Any]]
    recommended: str
    dose_mg_per_L: float
    cost_per_1000L: float
    confidence: ConfidenceLevel
    limitations: List[str]
    tier: DataTier


class HazardQuotient(BaseModel):
    parameter: str
    concentration: float
    hq_adult: float
    hq_child: float
    risk_level_adult: str
    risk_level_child: str
    is_carcinogenic: bool
    cancer_risk_adult: Optional[float] = None
    cancer_risk_child: Optional[float] = None


class HealthRiskAssessment(BaseModel):
    waterbody_id: str
    timestamp: datetime
    hazard_quotients: List[HazardQuotient]
    cumulative_hq_adult: float
    cumulative_hq_child: float
    overall_risk_adult: str
    overall_risk_child: str
    priority_contaminants: List[str]
    confidence: ConfidenceLevel
    tier: DataTier


class AnomalyPoint(BaseModel):
    timestamp: datetime
    parameter: str
    value: float
    expected_range: List[float]
    anomaly_score: float
    method: str
    severity: str
    probable_cause: Optional[str] = None


class AnomalyDetectionResult(BaseModel):
    waterbody_id: str
    parameter: str
    anomalies: List[AnomalyPoint]
    total_anomalies: int
    anomaly_rate: float
    recent_anomalies: List[AnomalyPoint]


class WQIResult(BaseModel):
    waterbody_id: str
    wqi: float
    category: str
    sub_indices: Dict[str, float]
    parameters_used: List[str]
    confidence: ConfidenceLevel
    tier: DataTier


class RankingResult(BaseModel):
    region: str
    region_type: str
    rankings: List[WQIResult]
    generated_at: datetime


class BloomRiskResult(BaseModel):
    waterbody_id: str
    risk_level: str  # "low", "medium", "high"
    probability: float
    factors: Dict[str, float]
    forecast_days: int
    confidence: ConfidenceLevel
    tier: DataTier


class WhatIfScenario(BaseModel):
    name: str
    description: str
    parameters: Dict[str, float]
    projected_wqi: Optional[float] = None
    projected_verdict: Optional[UsabilityVerdict] = None
    confidence: ConfidenceLevel
    note: str = "Illustrative only - not a prediction"


class ReportRequest(BaseModel):
    waterbody_id: str
    include_forecast: bool = True
    include_treatment: bool = True
    include_health: bool = True
    include_geochem: bool = True
    include_anomalies: bool = True
    include_source_hints: bool = True
    include_bloom: bool = True
    include_whatif: bool = True
    format: str = "pdf"

    @model_validator(mode="before")
    @classmethod
    def accept_station_id_alias(cls, data: Any) -> Any:
        if isinstance(data, dict) and "waterbody_id" not in data and "station_id" in data:
            data = dict(data)
            data["waterbody_id"] = data["station_id"]
        return data


class ReportResponse(BaseModel):
    report_id: str
    waterbody_id: str
    generated_at: datetime
    download_url: str
    size_bytes: int


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
    code: str


class SearchRequest(BaseModel):
    query: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    radius_km: Optional[float] = None
    water_body_type: Optional[WaterBodyType] = None
    limit: int = 10


class SearchResult(BaseModel):
    waterbodies: List[WaterBody]
    total: int
    query: str


class ReverseGeocodeResult(BaseModel):
    place_name: str
    lat: float
    lng: float
    address: Dict[str, str]


class PinInternetSource(BaseModel):
    source: str
    status: str  # "ok", "empty", "unavailable"
    items_found: int = 0
    note: Optional[str] = None


class PinReferenceWaterBody(BaseModel):
    id: str
    name: str
    water_body_type: str
    state: str = ""
    district: str = ""
    latitude: float
    longitude: float
    distance_km: float
    source: str
    tier: DataTier
    wqi_5yr: Optional[float] = None
    wqi_category: Optional[str] = None
    verdict_5yr: Optional[str] = None
    worst_contaminants: List[str] = []
    record_count_5yr: int = 0
    key_parameters: Dict[str, float] = {}


class PinReportResponse(BaseModel):
    lat: float
    lng: float
    place_name: str
    address: Dict[str, Any] = {}
    years: int = 5
    generated_at: datetime
    target_waterbody: WaterBody
    match_type: str  # "direct_station", "osm_discovered_interpolated", "spatial_interpolated"
    interpolation_sources: List[str] = []
    verdict: UsabilityResult
    wqi: Optional[WQIResult] = None
    contaminant_report: ContaminantReport
    geochem: GeochemExplanation
    health: HealthRiskAssessment
    treatment: Optional[TreatmentDesign] = None
    bloom: Optional[BloomRiskResult] = None
    climate_5yr: Dict[str, Any] = {}
    satellite_summary: Dict[str, Any] = {}
    internet_waterbodies: List[Dict[str, Any]] = []
    internet_borewells: List[Dict[str, Any]] = []
    internet_sources_status: List[PinInternetSource] = []
    reference_waterbodies: List[PinReferenceWaterBody] = []
    reference_summary: Dict[str, Any] = {}


class NearbyWaterBodiesResult(BaseModel):
    lat: float
    lng: float
    place_name: str
    waterbodies: List[WaterBody]
    closest: Optional[WaterBody] = None
    within_5km: int = 0
    within_10km: int = 0
    within_25km: int = 0