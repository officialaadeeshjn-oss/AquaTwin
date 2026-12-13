"""
Data collectors for various water quality sources.
Each collector handles a specific data source API/format.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

import pandas as pd
import requests

from backend.config import settings

logger = logging.getLogger(__name__)


class BaseCollector(ABC):
    """Abstract base class for data collectors."""
    
    def __init__(self, source_name: str):
        self.source_name = source_name
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "AquaTwin/2.0"})
    
    @abstractmethod
    def fetch_waterbodies(self, **kwargs) -> List[Dict[str, Any]]:
        """Fetch water body metadata."""
        pass
    
    @abstractmethod
    def fetch_records(
        self,
        waterbody_id: str,
        start_date: datetime,
        end_date: datetime,
        parameters: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch water quality records for a waterbody."""
        pass
    
    def _standardize_parameter(self, param: str) -> str:
        """Map source-specific parameter names to standard names."""
        mapping = {
            # CPCB/NWMP
            "pH": "ph",
            "Temperature": "temperature",
            "Dissolved Oxygen": "dissolved_oxygen",
            "BOD": "bod",
            "COD": "cod",
            "Total Coliform": "total_coliform",
            "Faecal Coliform": "fecal_coliform",
            "Conductivity": "ec",
            "TDS": "tds",
            "Turbidity": "turbidity",
            "Fluoride": "fluoride",
            "Arsenic": "arsenic",
            "Nitrate": "nitrate",
            "Iron": "iron",
            "Total Hardness": "total_hardness",
            "Calcium": "calcium",
            "Magnesium": "magnesium",
            "Chloride": "chloride",
            "Sulphate": "sulfate",
            "Lead": "lead",
            "Cadmium": "cadmium",
            "Chromium": "chromium",
            "Mercury": "mercury",
            "Ammonia": "ammonia",
            "Phosphate": "phosphate",
            # KSPCB
            "pH Value": "ph",
            "EC": "ec",
            "F": "fluoride",
            "As": "arsenic",
            "NO3": "nitrate",
            "Fe": "iron",
            "TH": "total_hardness",
            "Ca": "calcium",
            "Mg": "magnesium",
            "Cl": "chloride",
            "SO4": "sulfate",
            # WRIS
            "Water Level": "water_level",
            "Storage": "storage",
            # WQP
            "pH": "ph",
            "Specific conductance": "ec",
            "Turbidity": "turbidity",
            "Dissolved oxygen": "dissolved_oxygen",
        }
        return mapping.get(param, param.lower().replace(" ", "_"))
    
    def _standardize_unit(self, param: str, unit: str) -> str:
        """Standardize units."""
        unit = str(unit).strip().lower()
        if unit in ["mg/l", "mg/l.", "ppm", "milligram per liter"]:
            return "mg/L"
        if unit in ["µg/l", "ug/l", "ppb", "microgram per liter"]:
            return "µg/L"
        if unit in ["mpn/100ml", "mpn/100 ml", "cfu/100ml"]:
            return "MPN/100ml"
        if unit in ["ntu", "fnu"]:
            return "NTU"
        if unit in ["µs/cm", "us/cm", "microsiemens/cm"]:
            return "µS/cm"
        if unit in ["°c", "deg c", "celsius"]:
            return "°C"
        return unit


class CPCBCollector(BaseCollector):
    """Central Pollution Control Board (India) data collector."""
    
    def __init__(self):
        super().__init__("CPCB")
        self.base_url = "https://cpcb.nic.in"
    
    def fetch_waterbodies(self, state: Optional[str] = None, **kwargs) -> List[Dict[str, Any]]:
        """Fetch CPCB monitoring stations."""
        logger.info("CPCB collector: returning sample stations (replace with real API)")
        return [
            {
                "id": "CPCB_1234",
                "name": "Yamuna at Delhi (Okhla)",
                "water_body_type": "river",
                "latitude": 28.5355,
                "longitude": 77.2950,
                "state": "Delhi",
                "district": "South Delhi",
                "basin": "Ganga",
                "sub_basin": "Yamuna",
                "agency": "CPCB",
                "is_active": True,
            }
        ]
    
    def fetch_records(
        self,
        waterbody_id: str,
        start_date: datetime,
        end_date: datetime,
        parameters: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch CPCB water quality records."""
        logger.info(f"CPCB collector: fetching records for {waterbody_id} (placeholder)")
        return []


class KSPCBCollector(BaseCollector):
    """Karnataka State Pollution Control Board data collector."""
    
    def __init__(self):
        super().__init__("KSPCB")
        self.base_url = "https://kspcb.gov.in"
    
    def fetch_waterbodies(self, state: Optional[str] = None, **kwargs) -> List[Dict[str, Any]]:
        """Fetch KSPCB monitoring stations."""
        logger.info("KSPCB collector: returning sample stations (replace with real API)")
        return [
            {
                "id": "KSPCB_JAKKASANDRA",
                "name": "Jakkasandra Lake",
                "water_body_type": "lake",
                "latitude": 12.9083,
                "longitude": 77.5925,
                "state": "Karnataka",
                "district": "Bengaluru Urban",
                "basin": "Cauvery",
                "sub_basin": "Vrishabhavathi",
                "agency": "KSPCB",
                "is_active": True,
            }
        ]
    
    def fetch_records(
        self,
        waterbody_id: str,
        start_date: datetime,
        end_date: datetime,
        parameters: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch KSPCB water quality records."""
        logger.info(f"KSPCB collector: fetching records for {waterbody_id} (placeholder)")
        return []


class WRISCollector(BaseCollector):
    """India-WRIS (Water Resources Information System) collector."""
    
    def __init__(self):
        super().__init__("India-WRIS")
        self.base_url = "https://indiawris.gov.in"
    
    def fetch_waterbodies(self, basin: Optional[str] = None, **kwargs) -> List[Dict[str, Any]]:
        """Fetch WRIS stations."""
        logger.info("WRIS collector: returning sample stations (replace with real API)")
        return [
            {
                "id": "WRIS_3456",
                "name": "Hussain Sagar Lake",
                "water_body_type": "lake",
                "latitude": 17.4239,
                "longitude": 78.4738,
                "state": "Telangana",
                "district": "Hyderabad",
                "basin": "Krishna",
                "sub_basin": "Musi",
                "agency": "India-WRIS",
                "is_active": True,
            }
        ]
    
    def fetch_records(
        self,
        waterbody_id: str,
        start_date: datetime,
        end_date: datetime,
        parameters: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch WRIS records."""
        logger.info(f"WRIS collector: fetching records for {waterbody_id} (placeholder)")
        return []


class WQPCollector(BaseCollector):
    """Water Quality Portal (USGS/EPA) collector for international data."""
    
    def __init__(self):
        super().__init__("Water Quality Portal")
        self.base_url = "https://www.waterqualitydata.us/data/Result/search"
    
    def fetch_waterbodies(self, bbox: Optional[List[float]] = None, **kwargs) -> List[Dict[str, Any]]:
        """Fetch WQP stations within bounding box."""
        logger.info("WQP collector: returning sample stations (replace with real API)")
        return [
            {
                "id": "WQP_7890",
                "name": "Chilika Lake",
                "water_body_type": "lake",
                "latitude": 19.7056,
                "longitude": 85.3181,
                "state": "Odisha",
                "district": "Puri",
                "basin": "Mahanadi",
                "sub_basin": None,
                "agency": "Water Quality Portal",
                "is_active": True,
            }
        ]
    
    def fetch_records(
        self,
        waterbody_id: str,
        start_date: datetime,
        end_date: datetime,
        parameters: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch WQP records via REST API."""
        logger.info(f"WQP collector: fetching records for {waterbody_id} (placeholder)")
        return []


class SatelliteCollector:
    """Sentinel-2 satellite data collector via Copernicus/Sentinel Hub."""
    
    def __init__(self):
        self.client_id = getattr(settings, 'satellite_client_id', "")
        self.client_secret = getattr(settings, 'satellite_client_secret', "")
        self.base_url = "https://services.sentinel-hub.com"
    
    def get_water_indices(
        self,
        latitude: float,
        longitude: float,
        start_date: datetime,
        end_date: datetime,
        buffer_km: float = 1.0,
    ) -> pd.DataFrame:
        """Get water quality indices from Sentinel-2."""
        logger.info(f"Satellite collector: fetching indices for ({latitude}, {longitude}) (placeholder)")
        
        # Generate synthetic data matching expected format
        dates = pd.date_range(start_date, end_date, freq="16D")
        n = len(dates)
        
        import numpy as np
        np.random.seed(int(latitude * 1000 + longitude * 1000) % 2**32)
        
        return pd.DataFrame({
            "timestamp": dates,
            "ndwi": np.random.normal(0.3, 0.15, n).clip(-1, 1),
            "mndwi": np.random.normal(0.4, 0.1, n).clip(-1, 1),
            "ndci": np.random.normal(0.1, 0.08, n).clip(-1, 1),
            "turbidity_index": np.random.normal(0.2, 0.15, n).clip(0, 1),
            "chlorophyll_index": np.random.normal(0.05, 0.04, n).clip(0, 1),
            "cloud_probability": np.random.uniform(0, 40, n),
        })


# Collector registry
COLLECTORS = {
    "cpcb": CPCBCollector,
    "kspcb": KSPCBCollector,
    "wris": WRISCollector,
    "wqp": WQPCollector,
    "satellite": SatelliteCollector,
}


def get_collector(source: str):
    """Get collector instance by source name."""
    if source not in COLLECTORS:
        raise ValueError(f"Unknown collector: {source}")
    return COLLECTORS[source]()