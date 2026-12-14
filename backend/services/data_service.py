"""
Data Service - Core data management for AquaTwin v2.
Handles water body metadata, water quality records, and data fusion.
"""
from __future__ import annotations

import logging
import math
import pickle
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, Polygon, MultiPolygon
from shapely.ops import nearest_points

from backend.config import settings
from backend.schemas import (
    WaterBody, WaterBodyListResponse, WaterQualityRecord, WaterBodyType,
    ParameterSummary, ParameterStatus, ConfidenceLevel, UsabilityVerdict, UsabilityResult,
    DataTier, NearbyWaterBodiesResult, ReverseGeocodeResult, SearchResult, SearchRequest,
    ContaminantReport
)
from backend.data.collectors import CPCBCollector, KSPCBCollector, WRISCollector, WQPCollector
from backend.data.processors import DataProcessor
from backend.data.satellite import SatelliteProcessor

logger = logging.getLogger(__name__)


class DataService:
    """Main data service for AquaTwin v2."""
    
    def __init__(self):
        self.waterbodies_gdf: Optional[gpd.GeoDataFrame] = None
        self.records_df: Optional[pd.DataFrame] = None
        self.satellite_cache: Dict[str, pd.DataFrame] = {}
        self.processor = DataProcessor()
        self.collectors = {
            "cpcb": CPCBCollector(),
            "kspcb": KSPCBCollector(),
            "wris": WRISCollector(),
            "wqp": WQPCollector(),
        }
        self.satellite = SatelliteProcessor()
        self._load_cached_data()
    
    def _build_records_index(self) -> None:
        """Build O(1) lookup index of records by waterbody_id."""
        if self.records_df is not None and len(self.records_df) > 0:
            self._records_by_wb = {
                wb_id: grp for wb_id, grp in self.records_df.groupby("waterbody_id", sort=False)
            }
            self._records_by_wb_len = len(self.records_df)
        else:
            self._records_by_wb = {}
            self._records_by_wb_len = 0

    def _get_wb_records_df(
        self,
        waterbody_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        if self.records_df is None or len(self.records_df) == 0:
            return pd.DataFrame()
        if not hasattr(self, "_records_by_wb") or getattr(self, "_records_by_wb_len", -1) != len(self.records_df):
            self._build_records_index()
        df = self._records_by_wb.get(waterbody_id, self.records_df.iloc[0:0])
        if len(df) == 0:
            return df
        if start_date is not None:
            df = df[df["timestamp"] >= start_date]
        if end_date is not None:
            df = df[df["timestamp"] <= end_date]
        return df

    def _load_cached_data(self) -> None:
        """Load pre-computed sample data if available."""
        cache_dir = Path("sample_data")
        waterbodies_file = cache_dir / "waterbodies.parquet"
        records_file = cache_dir / "records.parquet"
        
        if waterbodies_file.exists() and records_file.exists():
            try:
                self.waterbodies_gdf = gpd.read_parquet(waterbodies_file)
                self.records_df = pd.read_parquet(records_file)
                logger.info(f"Loaded cached data: {len(self.waterbodies_gdf)} waterbodies, {len(self.records_df)} records")
            except Exception as e:
                logger.warning(f"Failed to load cached data: {e}")
                self._create_sample_data()
        else:
            self._create_sample_data()
        self._build_records_index()
    
    def _create_sample_data(self) -> None:
        """Create sample data for offline demo - 3 Bengaluru lakes."""
        logger.info("Creating sample data for demo...")
        
        # Sample waterbodies - Bengaluru lakes
        sample_waterbodies = [
            {
                "id": "WB_JAKKASANDRA",
                "name": "Jakkasandra Lake",
                "water_body_type": WaterBodyType.LAKE,
                "latitude": 12.9083,
                "longitude": 77.5925,
                "state": "Karnataka",
                "district": "Bengaluru Urban",
                "basin": "Cauvery",
                "sub_basin": "Vrishabhavathi",
                "agency": "KSPCB",
                "is_active": True,
                "area_sqkm": 0.12,
                "perimeter_km": 1.45,
            },
            {
                "id": "WB_BELLANDUR",
                "name": "Bellandur Lake",
                "water_body_type": WaterBodyType.LAKE,
                "latitude": 12.9318,
                "longitude": 77.6792,
                "state": "Karnataka",
                "district": "Bengaluru Urban",
                "basin": "Cauvery",
                "sub_basin": "Vrishabhavathi",
                "agency": "KSPCB",
                "is_active": True,
                "area_sqkm": 3.6,
                "perimeter_km": 9.2,
            },
            {
                "id": "WB_KAIKONDRAHALLI",
                "name": "Kaikondrahalli Lake",
                "water_body_type": WaterBodyType.LAKE,
                "latitude": 12.9212,
                "longitude": 77.6968,
                "state": "Karnataka",
                "district": "Bengaluru Urban",
                "basin": "Cauvery",
                "sub_basin": "Vrishabhavathi",
                "agency": "KSPCB",
                "is_active": True,
                "area_sqkm": 0.20,
                "perimeter_km": 1.8,
            },
            {
                "id": "WB_SANAKAYANAHALLI",
                "name": "Sankey Tank",
                "water_body_type": WaterBodyType.LAKE,
                "latitude": 13.0067,
                "longitude": 77.5580,
                "state": "Karnataka",
                "district": "Bengaluru Urban",
                "basin": "Cauvery",
                "sub_basin": "Vrishabhavathi",
                "agency": "KSPCB",
                "is_active": True,
                "area_sqkm": 0.37,
                "perimeter_km": 3.2,
            },
            {
                "id": "WB_ULSOOR",
                "name": "Ulsoor Lake",
                "water_body_type": WaterBodyType.LAKE,
                "latitude": 12.9789,
                "longitude": 77.6162,
                "state": "Karnataka",
                "district": "Bengaluru Urban",
                "basin": "Cauvery",
                "sub_basin": "Vrishabhavathi",
                "agency": "KSPCB",
                "is_active": True,
                "area_sqkm": 0.50,
                "perimeter_km": 3.5,
            },
        ]
        
        self.waterbodies_gdf = gpd.GeoDataFrame(
            sample_waterbodies,
            geometry=[Point(s["longitude"], s["latitude"]) for s in sample_waterbodies],
            crs="EPSG:4326"
        )
        
        # Generate synthetic records for 7 years
        np.random.seed(42)
        records = []
        end_date = datetime.now()
        start_date = end_date - timedelta(days=7*365)
        
        for wb in sample_waterbodies:
            wb_id = wb["id"]
            n_records = np.random.randint(80, 200)
            dates = pd.date_range(start_date, end_date, periods=n_records)
            
            # Base parameters with realistic ranges per lake
            if "JAKKASANDRA" in wb_id:
                base_params = {
                    "ph": (7.2, 0.3), "tds": (450, 80), "turbidity": (8, 5),
                    "fluoride": (0.8, 0.2), "arsenic": (0.008, 0.004), "nitrate": (35, 15),
                    "iron": (0.4, 0.2), "manganese": (0.08, 0.04), "total_hardness": (280, 40),
                    "chloride": (180, 40), "sulfate": (120, 30), "dissolved_oxygen": (3.5, 1.2),
                    "bod": (12, 6), "cod": (25, 10), "ammonia": (1.2, 0.6),
                    "phosphate": (0.15, 0.08), "total_coliform": (15000, 8000), "e_coli": (8000, 4000),
                }
            elif "BELLANDUR" in wb_id:
                base_params = {
                    "ph": (7.5, 0.4), "tds": (600, 100), "turbidity": (25, 15),
                    "fluoride": (1.0, 0.3), "arsenic": (0.012, 0.006), "nitrate": (55, 20),
                    "iron": (0.8, 0.4), "manganese": (0.15, 0.08), "total_hardness": (350, 50),
                    "chloride": (250, 60), "sulfate": (180, 40), "dissolved_oxygen": (2.0, 1.5),
                    "bod": (25, 15), "cod": (50, 25), "ammonia": (3.0, 1.5),
                    "phosphate": (0.4, 0.2), "total_coliform": (50000, 30000), "e_coli": (25000, 15000),
                }
            elif "KAIKONDRAHALLI" in wb_id:
                base_params = {
                    "ph": (7.0, 0.3), "tds": (350, 70), "turbidity": (5, 3),
                    "fluoride": (0.6, 0.2), "arsenic": (0.005, 0.003), "nitrate": (20, 10),
                    "iron": (0.3, 0.15), "manganese": (0.05, 0.02), "total_hardness": (200, 30),
                    "chloride": (120, 30), "sulfate": (80, 20), "dissolved_oxygen": (5.0, 1.0),
                    "bod": (6, 3), "cod": (15, 8), "ammonia": (0.5, 0.3),
                    "phosphate": (0.08, 0.04), "total_coliform": (5000, 3000), "e_coli": (2000, 1000),
                }
            elif "SANAKAYANAHALLI" in wb_id:
                base_params = {
                    "ph": (7.3, 0.3), "tds": (400, 60), "turbidity": (6, 4),
                    "fluoride": (0.7, 0.2), "arsenic": (0.006, 0.003), "nitrate": (25, 12),
                    "iron": (0.35, 0.2), "manganese": (0.06, 0.03), "total_hardness": (240, 35),
                    "chloride": (150, 35), "sulfate": (100, 25), "dissolved_oxygen": (4.5, 1.2),
                    "bod": (8, 4), "cod": (20, 10), "ammonia": (0.8, 0.4),
                    "phosphate": (0.1, 0.05), "total_coliform": (8000, 4000), "e_coli": (4000, 2000),
                }
            else:  # ULSOOR
                base_params = {
                    "ph": (7.4, 0.3), "tds": (380, 50), "turbidity": (7, 4),
                    "fluoride": (0.65, 0.2), "arsenic": (0.007, 0.003), "nitrate": (30, 12),
                    "iron": (0.4, 0.2), "manganese": (0.07, 0.03), "total_hardness": (220, 30),
                    "chloride": (140, 30), "sulfate": (90, 20), "dissolved_oxygen": (4.2, 1.0),
                    "bod": (10, 5), "cod": (22, 10), "ammonia": (1.0, 0.5),
                    "phosphate": (0.12, 0.06), "total_coliform": (12000, 6000), "e_coli": (6000, 3000),
                }
            
            for date in dates:
                for param, (mean, std) in base_params.items():
                    # Seasonal variation
                    month = date.month
                    seasonal_factor = 1.0
                    if param in ["nitrate", "phosphate", "ammonia"] and month in [6, 7, 8, 9]:
                        seasonal_factor = 1.5
                    elif param == "turbidity" and month in [6, 7, 8, 9]:
                        seasonal_factor = 2.0
                    elif param == "dissolved_oxygen" and month in [4, 5, 6]:
                        seasonal_factor = 0.8
                    elif param in ["bod", "cod"] and month in [6, 7, 8, 9]:
                        seasonal_factor = 1.3
                    
                    value = max(0, np.random.normal(mean * seasonal_factor, std))
                    
                    # Tier: 80% measured, 15% satellite-derived, 5% interpolated
                    tier_rand = np.random.random()
                    if tier_rand < 0.8:
                        tier = DataTier.MEASURED
                        confidence = 0.95
                    elif tier_rand < 0.95:
                        tier = DataTier.SATELLITE_DERIVED
                        confidence = 0.7
                    else:
                        tier = DataTier.INTERPOLATED
                        confidence = 0.5
                    
                    records.append(WaterQualityRecord(
                        waterbody_id=wb_id,
                        parameter=param,
                        value=round(value, 3),
                        unit=self._get_unit(param),
                        timestamp=date,
                        tier=tier,
                        confidence=confidence,
                        source=wb["agency"]
                    ))
        
        self.records_df = pd.DataFrame([r.model_dump() for r in records])
        self.records_df["timestamp"] = pd.to_datetime(self.records_df["timestamp"])
        
        # Save to cache (skip cleanly if parquet engine unavailable)
        try:
            cache_dir = Path("sample_data")
            cache_dir.mkdir(exist_ok=True)
            self.waterbodies_gdf.to_parquet(cache_dir / "waterbodies.parquet")
            self.records_df.to_parquet(cache_dir / "records.parquet")
        except Exception as e:
            logger.warning(f"Could not persist parquet cache: {e}")
        logger.info(f"Created sample data: {len(self.waterbodies_gdf)} waterbodies, {len(self.records_df)} records")
    
    def _get_unit(self, parameter: str) -> str:
        units = {
            "ph": "", "tds": "mg/L", "turbidity": "NTU", "fluoride": "mg/L",
            "arsenic": "mg/L", "nitrate": "mg/L", "iron": "mg/L",
            "manganese": "mg/L", "total_hardness": "mg/L CaCO3", "calcium": "mg/L",
            "magnesium": "mg/L", "chloride": "mg/L", "sulfate": "mg/L",
            "total_coliform": "MPN/100ml", "e_coli": "MPN/100ml",
            "lead": "mg/L", "cadmium": "mg/L", "chromium": "mg/L",
            "mercury": "mg/L", "ammonia": "mg/L", "phosphate": "mg/L",
            "dissolved_oxygen": "mg/L", "bod": "mg/L", "cod": "mg/L",
        }
        return units.get(parameter, "mg/L")
    
    def _compute_wqi(self, waterbody_id: str) -> Optional[Dict]:
        """Compute Water Quality Index for a waterbody."""
        if self.records_df is None:
            return None

        latest = self.records_df[
            self.records_df["waterbody_id"] == waterbody_id
        ].sort_values("timestamp").groupby("parameter").last()

        if latest.empty:
            return None

        from backend.models.wqi import compute_wqi_arithmetic, get_wqi_category

        param_values = latest["value"].to_dict()
        standards = settings.standards.drinking.model_dump()
        wqi, subindices = compute_wqi_arithmetic(param_values, standards)
        if not subindices:
            return None

        return {"wqi": round(wqi, 1), "category": get_wqi_category(wqi), "sub_indices": subindices}
    
    def _compute_verdict(self, waterbody_id: str) -> Optional[UsabilityVerdict]:
        """Compute usability verdict for a waterbody based on WQI."""
        wqi_result = self._compute_wqi(waterbody_id)
        if not wqi_result:
            return UsabilityVerdict.NOT_USABLE
        
        wqi = wqi_result["wqi"]
        if wqi <= 25:
            return UsabilityVerdict.DRINKING
        elif wqi <= 50:
            return UsabilityVerdict.BATHING
        elif wqi <= 75:
            return UsabilityVerdict.IRRIGATION
        elif wqi <= 100:
            return UsabilityVerdict.FISHING
        else:
            return UsabilityVerdict.NOT_USABLE
    
    # ==================== Water Body Methods ====================
    
    def get_waterbodies(
        self,
        bounds: Optional[Tuple[float, float, float, float]] = None,
        water_body_type: Optional[WaterBodyType] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        limit: int = 100,
    ) -> WaterBodyListResponse:
        """Get waterbodies with optional filters."""
        if self.waterbodies_gdf is None:
            return WaterBodyListResponse(waterbodies=[], total=0)
        
        gdf = self.waterbodies_gdf.copy()
        
        if bounds:
            minx, miny, maxx, maxy = bounds
            gdf = gdf.cx[minx:maxx, miny:maxy]
        
        if water_body_type:
            gdf = gdf[gdf["water_body_type"] == water_body_type.value]
        
        if state:
            gdf = gdf[gdf["state"].str.contains(state, case=False, na=False)]
        
        if district:
            gdf = gdf[gdf["district"].str.contains(district, case=False, na=False)]
        
        # Add parameter info
        waterbodies_list = []
        for _, row in gdf.head(limit).iterrows():
            wb_id = row["id"]
            wb_records = self.records_df[self.records_df["waterbody_id"] == wb_id] if self.records_df is not None else pd.DataFrame()
            params_available = wb_records["parameter"].unique().tolist() if len(wb_records) > 0 else []
            data_start = wb_records["timestamp"].min() if len(wb_records) > 0 else None
            data_end = wb_records["timestamp"].max() if len(wb_records) > 0 else None
            
            # Compute WQI and verdict if we have data
            wqi = None
            wqi_category = None
            verdict = None
            if len(wb_records) > 0:
                wqi_result = self._compute_wqi(wb_id)
                if wqi_result:
                    wqi = wqi_result["wqi"]
                    wqi_category = wqi_result["category"]
                verdict = self._compute_verdict(wb_id)
            
            waterbodies_list.append(WaterBody(
                **row.drop("geometry").to_dict(),
                parameters_available=params_available,
                data_start_year=data_start.year if data_start else None,
                data_end_year=data_end.year if data_end else None,
                record_count=len(wb_records),
                wqi=wqi,
                wqi_category=wqi_category,
                verdict=verdict,
            ))
        
        bounds_dict = None
        if len(gdf) > 0:
            total_bounds = gdf.total_bounds
            bounds_dict = {
                "minx": float(total_bounds[0]),
                "miny": float(total_bounds[1]),
                "maxx": float(total_bounds[2]),
                "maxy": float(total_bounds[3]),
            }
        
        return WaterBodyListResponse(
            waterbodies=waterbodies_list,
            total=len(gdf),
            bounds=bounds_dict,
        )
    
    def get_waterbody(self, waterbody_id: str) -> Optional[WaterBody]:
        """Get a single waterbody by ID."""
        if self.waterbodies_gdf is None:
            return None
        
        matches = self.waterbodies_gdf[self.waterbodies_gdf["id"] == waterbody_id]
        if len(matches) == 0:
            return None
        
        row = matches.iloc[0]
        wb_records = self.records_df[self.records_df["waterbody_id"] == waterbody_id] if self.records_df is not None else pd.DataFrame()
        params_available = wb_records["parameter"].unique().tolist() if len(wb_records) > 0 else []
        data_start = wb_records["timestamp"].min() if len(wb_records) > 0 else None
        data_end = wb_records["timestamp"].max() if len(wb_records) > 0 else None
        
        wqi = None
        wqi_category = None
        verdict = None
        if len(wb_records) > 0:
            # Compute WQI directly to avoid circular import
            wqi_result = self._compute_wqi(waterbody_id)
            if wqi_result:
                wqi = wqi_result["wqi"]
                wqi_category = wqi_result["category"]
            verdict = self._compute_verdict(waterbody_id)
        
        return WaterBody(
            **row.drop("geometry").to_dict(),
            parameters_available=params_available,
            data_start_year=data_start.year if data_start else None,
            data_end_year=data_end.year if data_end else None,
            record_count=len(wb_records),
            wqi=wqi,
            wqi_category=wqi_category,
            verdict=verdict,
        )
    
    # ==================== Records Methods ====================
    
    def get_records(
        self,
        waterbody_id: str,
        parameter: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[WaterQualityRecord]:
        """Get water quality records for a waterbody."""
        if self.records_df is None:
            return []
        
        df = self.records_df[self.records_df["waterbody_id"] == waterbody_id].copy()
        
        if parameter:
            df = df[df["parameter"] == parameter]
        
        if start_date:
            df = df[df["timestamp"] >= start_date]
        
        if end_date:
            df = df[df["timestamp"] <= end_date]
        
        df = df.sort_values("timestamp")
        return [WaterQualityRecord(**row) for _, row in df.iterrows()]
    
    def _summarize_param_df(self, param_df: pd.DataFrame, parameter: str) -> Optional[ParameterSummary]:
        """Vectorized ParameterSummary computation without row-wise Pydantic allocation."""
        if param_df is None or len(param_df) == 0:
            return None

        ordered = param_df.sort_values("timestamp")
        values = ordered["value"].to_numpy(dtype=float)
        if len(values) == 0:
            return None

        tiers_series = ordered["tier"].astype(str)
        tier_counts_raw = tiers_series.value_counts().to_dict()
        dominant_tier_raw = max(tier_counts_raw, key=tier_counts_raw.get) if tier_counts_raw else DataTier.MEASURED.value
        try:
            dominant_tier = DataTier(dominant_tier_raw)
        except ValueError:
            dominant_tier = DataTier.MEASURED

        avg_confidence = float(ordered["confidence"].mean()) if "confidence" in ordered else 0.7
        limit, limit_type = self._get_standard_limit(parameter)

        exceedance_count = 0
        if limit is not None:
            if limit_type == "max":
                exceedance_count = int((values > limit).sum())
            elif limit_type == "min":
                exceedance_count = int((values < limit).sum())

        months = ordered["timestamp"].dt.month
        seasons = months.map(self._get_season)
        seasonal = ordered.groupby(seasons)["value"].mean().to_dict()

        trend, trend_p = self._compute_trend(values.tolist())

        mean_val = float(np.mean(values))
        status = ParameterStatus.WITHIN_LIMIT
        if limit is not None:
            if (limit_type == "max" and mean_val > limit) or (limit_type == "min" and mean_val < limit):
                status = ParameterStatus.EXCEEDS_LIMIT
        if tier_counts_raw.get(DataTier.INTERPOLATED.value, 0) > len(values) * 0.5:
            status = ParameterStatus.INTERPOLATED

        unit_val = str(ordered["unit"].iloc[0]) if "unit" in ordered and len(ordered["unit"]) > 0 else ""

        return ParameterSummary(
            parameter=parameter,
            unit=unit_val,
            mean=mean_val,
            median=float(np.median(values)),
            min=float(np.min(values)),
            max=float(np.max(values)),
            std=float(np.std(values)),
            count=len(values),
            exceedance_count=exceedance_count,
            exceedance_rate=exceedance_count / len(values) if len(values) else 0.0,
            limit=limit,
            limit_type=limit_type,
            status=status,
            confidence=avg_confidence,
            tier=dominant_tier,
            seasonal_pattern={str(k): float(v) for k, v in seasonal.items()},
            trend=trend,
            trend_p_value=trend_p,
        )

    def get_parameter_summary(
        self,
        waterbody_id: str,
        parameter: str,
        years: int = 7,
    ) -> Optional[ParameterSummary]:
        """Get statistical summary for a parameter at a waterbody."""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=years * 365)
        df = self._get_wb_records_df(waterbody_id, start_date=start_date, end_date=end_date)
        if len(df) == 0:
            return None
        return self._summarize_param_df(df[df["parameter"] == parameter], parameter)
    
    def _get_season(self, month: int) -> str:
        if month in [3, 4, 5]:
            return "pre_monsoon"
        elif month in [6, 7, 8, 9]:
            return "monsoon"
        elif month in [10, 11]:
            return "post_monsoon"
        else:
            return "winter"
    
    def _compute_trend(self, values: List[float]) -> Tuple[Optional[str], Optional[float]]:
        if len(values) < 4:
            return None, None
        try:
            from scipy import stats
            x = np.arange(len(values))
            slope, intercept, r_value, p_value, std_err = stats.linregress(x, values)
            if p_value < 0.05:
                if slope > 0:
                    return "increasing", p_value
                else:
                    return "decreasing", p_value
            return "stable", p_value
        except:
            return None, None
    
    def _get_standard_limit(self, parameter: str) -> Tuple[Optional[float], Optional[str]]:
        """Get drinking water standard limit for a parameter."""
        standards = settings.standards.drinking.model_dump()
        if parameter in standards:
            lim = standards[parameter]
            if lim.get("max") is not None:
                return lim["max"], "max"
            if lim.get("min") is not None:
                return lim["min"], "min"
        return None, None
    
    # ==================== Analysis Methods ====================
    
    def get_usability_verdict(self, waterbody_id: str, years: int = 7) -> UsabilityResult:
        """Compute usability verdict for a waterbody."""
        waterbody = self.get_waterbody(waterbody_id)
        if not waterbody:
            return UsabilityResult(
                verdict=UsabilityVerdict.NOT_USABLE,
                confidence=ConfidenceLevel.INSUFFICIENT,
                reasons=["Waterbody not found"],
                parameters_checked=0,
                parameters_exceeding=0,
                details={},
                plain_language="Unknown waterbody",
            )
        
        end_date = datetime.now()
        start_date = end_date - timedelta(days=years * 365)
        
        wb_df = self._get_wb_records_df(waterbody_id, start_date=start_date, end_date=end_date)
        if len(wb_df) == 0:
            return UsabilityResult(
                verdict=UsabilityVerdict.NOT_USABLE,
                confidence=ConfidenceLevel.INSUFFICIENT,
                reasons=["No data available for assessment"],
                parameters_checked=0,
                parameters_exceeding=0,
                details={},
                plain_language="No monitoring data available",
            )
        
        details = {}
        exceeding = 0
        checked = 0
        reasons = []
        
        for param, param_df in wb_df.groupby("parameter", sort=False):
            summary = self._summarize_param_df(param_df, str(param))
            if summary:
                details[str(param)] = summary
                checked += 1
                if summary.status == ParameterStatus.EXCEEDS_LIMIT:
                    exceeding += 1
                    limit_str = f">{summary.limit}" if summary.limit_type == "max" else f"<{summary.limit}"
                    reasons.append(
                        f"{param}: {summary.mean:.2f} {summary.unit} (limit {limit_str} {summary.unit}) "
                        f"exceeded in {summary.exceedance_count}/{summary.count} samples"
                    )
        
        def check_category_exceeds(category_standards: Dict[str, Dict]) -> bool:
            for param, lim in category_standards.items():
                if param not in details:
                    continue
                val = details[param].mean
                if lim.get("max") is not None and val > lim["max"]:
                    return True
                if lim.get("min") is not None and val < lim["min"]:
                    return True
            return False

        drinking_exceed = check_category_exceeds(settings.standards.drinking.model_dump())
        bathing_exceed = check_category_exceeds(settings.standards.bathing.model_dump())
        irrigation_exceed = check_category_exceeds(settings.standards.irrigation.model_dump())
        fishing_exceed = check_category_exceeds(settings.standards.fishing.model_dump())
        
        # Confidence based on data availability
        param_confidences = [d.confidence for d in details.values()]
        avg_confidence = np.mean(param_confidences) if param_confidences else 0
        
        if avg_confidence >= 0.8:
            confidence = ConfidenceLevel.HIGH
        elif avg_confidence >= 0.6:
            confidence = ConfidenceLevel.MEDIUM
        elif avg_confidence >= 0.4:
            confidence = ConfidenceLevel.LOW
        else:
            confidence = ConfidenceLevel.INSUFFICIENT
        
        if not drinking_exceed:
            verdict = UsabilityVerdict.DRINKING
            plain = "Safe for drinking after conventional treatment"
        elif not bathing_exceed:
            verdict = UsabilityVerdict.BATHING
            plain = "Safe for bathing; not safe for drinking"
        elif not irrigation_exceed:
            verdict = UsabilityVerdict.IRRIGATION
            plain = "Safe for irrigation; not safe for bathing or drinking"
        elif not fishing_exceed:
            verdict = UsabilityVerdict.FISHING
            plain = "Supports aquatic life/fishing; not safe for human use"
        else:
            verdict = UsabilityVerdict.NOT_USABLE
            plain = "Not safe for any designated use"
        
        return UsabilityResult(
            verdict=verdict,
            confidence=confidence,
            reasons=reasons,
            parameters_checked=checked,
            parameters_exceeding=exceeding,
            details=details,
            plain_language=plain,
        )
    
    def get_contaminant_report(self, waterbody_id: str, years: int = 7) -> ContaminantReport:
        """Generate comprehensive contaminant report."""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=years * 365)
        
        wb_df = self._get_wb_records_df(waterbody_id, start_date=start_date, end_date=end_date)
        if len(wb_df) == 0:
            return ContaminantReport(
                waterbody_id=waterbody_id,
                period_years=years,
                parameters=[],
                worst_contaminants=[],
                seasonal_summary={},
                trend_summary={},
            )
        
        parameters = []
        worst_contaminants = []
        seasonal_summary = {}
        trend_summary = {}
        
        for param, param_df in wb_df.groupby("parameter", sort=False):
            p_name = str(param)
            summary = self._summarize_param_df(param_df, p_name)
            if not summary:
                continue
            if summary.status == ParameterStatus.EXCEEDS_LIMIT:
                parameters.append(summary)
                worst_contaminants.append(p_name)
            if summary.seasonal_pattern:
                seasonal_summary[p_name] = summary.seasonal_pattern
            if summary.trend:
                trend_summary[p_name] = summary.trend
        
        return ContaminantReport(
            waterbody_id=waterbody_id,
            period_years=years,
            parameters=parameters,
            worst_contaminants=worst_contaminants,
            seasonal_summary=seasonal_summary,
            trend_summary=trend_summary,
        )
    
    # ==================== Satellite Methods ====================
    
    def get_satellite_data(
        self,
        waterbody_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """Get satellite-derived water quality indices."""
        waterbody = self.get_waterbody(waterbody_id)
        if not waterbody:
            return pd.DataFrame()
        
        cache_key = f"{waterbody_id}_{start_date}_{end_date}"
        if cache_key in self.satellite_cache:
            return self.satellite_cache[cache_key]
        
        if start_date is None:
            start_date = datetime.now() - timedelta(days=7*365)
        if end_date is None:
            end_date = datetime.now()
        
        df = self.satellite.get_water_indices(
            waterbody.latitude, waterbody.longitude, start_date, end_date
        )
        df["waterbody_id"] = waterbody_id
        
        self.satellite_cache[cache_key] = df
        return df
    
    # ==================== Nearby Search ====================
    
    def find_nearby_waterbodies(
        self,
        lat: float,
        lng: float,
        max_distance_km: float = 25,
    ) -> NearbyWaterBodiesResult:
        """Find waterbodies near a point."""
        if self.waterbodies_gdf is None:
            return NearbyWaterBodiesResult(
                lat=lat, lng=lng, place_name="Unknown location",
                waterbodies=[], within_5km=0, within_10km=0, within_25km=0
            )
        
        point = Point(lng, lat)
        
        # Reverse geocode (simplified)
        place_name = self._reverse_geocode(lat, lng)
        
        nearby = []
        within_5km = within_10km = within_25km = 0
        
        for _, wb in self.waterbodies_gdf.iterrows():
            wb_point = Point(wb["longitude"], wb["latitude"])
            distance = self._haversine_distance(lat, lng, wb["latitude"], wb["longitude"])
            
            if distance <= max_distance_km:
                wb_records = self.records_df[self.records_df["waterbody_id"] == wb["id"]] if self.records_df is not None else pd.DataFrame()
                
                wqi = None
                wqi_category = None
                verdict = None
                if len(wb_records) > 0:
                    wqi_result = self._compute_wqi(wb["id"])
                    if wqi_result:
                        wqi = wqi_result["wqi"]
                        wqi_category = wqi_result["category"]
                    verdict = self._compute_verdict(wb["id"])
                
                wb_obj = WaterBody(
                    **wb.drop("geometry").to_dict(),
                    parameters_available=wb_records["parameter"].unique().tolist() if len(wb_records) > 0 else [],
                    data_start_year=wb_records["timestamp"].min().year if len(wb_records) > 0 else None,
                    data_end_year=wb_records["timestamp"].max().year if len(wb_records) > 0 else None,
                    record_count=len(wb_records),
                    wqi=wqi,
                    wqi_category=wqi_category,
                    verdict=verdict,
                    distance_km=round(distance, 2),
                )
                nearby.append(wb_obj)
                
                if distance <= 5:
                    within_5km += 1
                if distance <= 10:
                    within_10km += 1
                if distance <= 25:
                    within_25km += 1
        
        # Sort by distance
        nearby.sort(key=lambda x: x.distance_km or 999)
        
        return NearbyWaterBodiesResult(
            lat=lat, lng=lng, place_name=place_name,
            waterbodies=nearby,
            closest=nearby[0] if nearby else None,
            within_5km=within_5km,
            within_10km=within_10km,
            within_25km=within_25km,
        )
    
    def _haversine_distance(self, lat1: float, lng1: float, lat2: float, lng2: float) -> float:
        """Calculate distance in km between two points."""
        R = 6371  # Earth radius in km
        dlat = math.radians(lat2 - lat1)
        dlng = math.radians(lng2 - lng1)
        a = (math.sin(dlat/2)**2 + 
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * 
             math.sin(dlng/2)**2)
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
        return R * c
    
    def _reverse_geocode(self, lat: float, lng: float) -> str:
        """Simple reverse geocode using OSM Nominatim (with caching)."""
        # In production, use Nominatim/Photon API with caching
        # For demo, return approximate location
        return f"Location ({lat:.4f}, {lng:.4f})"
    
    # ==================== Search ====================
    
    def search_waterbodies(self, request: SearchRequest) -> SearchResult:
        """Search waterbodies by query and/or location."""
        if self.waterbodies_gdf is None:
            return SearchResult(waterbodies=[], total=0, query=request.query)
        
        gdf = self.waterbodies_gdf.copy()
        
        # Text search
        if request.query:
            query_lower = request.query.lower()
            mask = (
                gdf["name"].str.lower().str.contains(query_lower, na=False) |
                gdf["state"].str.lower().str.contains(query_lower, na=False) |
                gdf["district"].str.lower().str.contains(query_lower, na=False) |
                gdf["basin"].str.lower().str.contains(query_lower, na=False)
            )
            gdf = gdf[mask]
        
        # Location filter
        if request.lat is not None and request.lng is not None and request.radius_km:
            gdf = gdf[gdf.geometry.apply(
                lambda geom: self._haversine_distance(request.lat, request.lng, geom.y, geom.x) <= request.radius_km
            )]
        
        # Type filter
        if request.water_body_type:
            gdf = gdf[gdf["water_body_type"] == request.water_body_type.value]
        
        # Limit and convert
        gdf = gdf.head(request.limit)
        
        waterbodies = []
        for _, row in gdf.iterrows():
            wb_records = self.records_df[self.records_df["waterbody_id"] == row["id"]] if self.records_df is not None else pd.DataFrame()
            params_available = wb_records["parameter"].unique().tolist() if len(wb_records) > 0 else []
            data_start = wb_records["timestamp"].min() if len(wb_records) > 0 else None
            data_end = wb_records["timestamp"].max() if len(wb_records) > 0 else None
            
            waterbodies.append(WaterBody(
                **row.drop("geometry").to_dict(),
                parameters_available=params_available,
                data_start_year=data_start.year if data_start else None,
                data_end_year=data_end.year if data_end else None,
                record_count=len(wb_records),
            ))
        
        return SearchResult(
            waterbodies=waterbodies,
            total=len(gdf),
            query=request.query or "",
        )


import math  # Add at top of file