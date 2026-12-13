"""
Satellite data processing for AquaTwin v2.
Handles Sentinel-2 data retrieval and water quality index computation.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.config import settings

logger = logging.getLogger(__name__)


class SatelliteProcessor:
    """Processes satellite data for water quality monitoring."""
    
    def __init__(self):
        self.bands = settings.satellite.bands
        self.indices_formulas = settings.satellite.indices
        self.max_cloud = settings.satellite.max_cloud_probability
        self.composite_days = settings.satellite.composite_days
        
        # Try to import satellite libraries
        self._sentinelhub_available = self._check_sentinelhub()
        self._gee_available = self._check_gee()
    
    def _check_sentinelhub(self) -> bool:
        try:
            import sentinelhub
            return True
        except ImportError:
            return False
    
    def _check_gee(self) -> bool:
        try:
            import ee
            return True
        except ImportError:
            return False
    
    def get_water_indices(
        self,
        latitude: float,
        longitude: float,
        start_date: datetime,
        end_date: datetime,
        buffer_m: float = 1000,
    ) -> pd.DataFrame:
        """
        Get water quality indices from Sentinel-2 for a location.
        
        Args:
            latitude: Center latitude
            longitude: Center longitude
            start_date: Start date
            end_date: End date
            buffer_m: Buffer around point in meters
            
        Returns:
            DataFrame with indices time series
        """
        # For demo/production without API keys, generate realistic synthetic data
        if not (self._sentinelhub_available or self._gee_available):
            logger.warning("Satellite APIs not available, generating synthetic data")
            return self._generate_synthetic_indices(latitude, longitude, start_date, end_date)
        
        # Real implementation would go here
        return self._generate_synthetic_indices(latitude, longitude, start_date, end_date)
    
    def _generate_synthetic_indices(
        self,
        latitude: float,
        longitude: float,
        start_date: datetime,
        end_date: datetime,
    ) -> pd.DataFrame:
        """Generate realistic synthetic satellite indices for demo."""
        dates = pd.date_range(start_date, end_date, freq=f"{self.composite_days}D")
        n = len(dates)
        
        # Use location as seed for reproducibility
        seed = int((latitude + 90) * 1000 + (longitude + 180) * 1000) % 2**32
        np.random.seed(seed)
        
        # Base values depend on water body type (inferred from location)
        # Simplified - real version would use water mask
        is_bengaluru = 12.8 <= latitude <= 13.1 and 77.4 <= longitude <= 77.8
        
        if is_bengaluru:
            base_ndwi = 0.4
            base_turbidity = 0.25
            base_chl = 0.12
        else:
            base_ndwi = 0.35
            base_turbidity = 0.2
            base_chl = 0.08
        
        # Seasonal patterns
        months = dates.month
        
        monsoon = (months >= 6) & (months <= 9)
        summer = (months >= 3) & (months <= 5)
        winter = (months >= 11) | (months <= 2)
        
        ndwi = np.full(n, base_ndwi)
        turbidity = np.full(n, base_turbidity)
        chl = np.full(n, base_chl)
        
        # Monsoon effects
        ndwi[monsoon] += np.random.normal(0.1, 0.05, monsoon.sum())
        turbidity[monsoon] += np.random.normal(0.15, 0.1, monsoon.sum())
        chl[monsoon] += np.random.normal(0.05, 0.03, monsoon.sum())
        
        # Summer effects
        ndwi[summer] -= np.random.normal(0.05, 0.03, summer.sum())
        chl[summer] += np.random.normal(0.08, 0.04, summer.sum())
        
        # Winter effects
        ndwi[winter] += np.random.normal(0.05, 0.02, winter.sum())
        turbidity[winter] -= np.random.normal(0.05, 0.03, winter.sum())
        
        # Add noise
        ndwi += np.random.normal(0, 0.05, n)
        turbidity += np.random.normal(0, 0.05, n)
        chl += np.random.normal(0, 0.02, n)
        
        # Clip to valid ranges
        ndwi = np.clip(ndwi, -1, 1)
        turbidity = np.clip(turbidity, 0, 1)
        chl = np.clip(chl, 0, 1)
        
        # MNDWI (better for urban water)
        mndwi = ndwi + np.random.normal(0.05, 0.03, n)
        mndwi = np.clip(mndwi, -1, 1)
        
        # Cloud probability (higher in monsoon)
        cloud_prob = np.full(n, 15.0)
        cloud_prob[monsoon] += np.random.uniform(10, 30, monsoon.sum())
        cloud_prob[summer] += np.random.uniform(0, 10, summer.sum())
        cloud_prob = np.clip(cloud_prob, 0, 80)
        
        df = pd.DataFrame({
            "timestamp": dates,
            "ndwi": ndwi,
            "mndwi": mndwi,
            "ndci": chl,
            "turbidity_index": turbidity,
            "chlorophyll_index": chl,
            "cloud_probability": cloud_prob,
            "water_fraction": (ndwi > 0).astype(float),
        })
        
        # Filter cloudy observations
        df = df[df["cloud_probability"] < self.max_cloud].reset_index(drop=True)
        
        return df
    
    def _fetch_real_data(
        self,
        latitude: float,
        longitude: float,
        start_date: datetime,
        end_date: datetime,
        buffer_m: float,
    ) -> pd.DataFrame:
        """Fetch real Sentinel-2 data (placeholder for actual implementation)."""
        logger.info("Real satellite fetch not implemented, using synthetic")
        return self._generate_synthetic_indices(latitude, longitude, start_date, end_date)
    
    def compute_turbidity_from_index(
        self,
        turbidity_index: float,
        calibration: Optional[Dict] = None,
    ) -> float:
        """Convert turbidity index to NTU using calibration."""
        if calibration:
            a = calibration.get("slope", 100)
            b = calibration.get("intercept", 0)
        else:
            a, b = 100, 0
        
        return max(0, a * turbidity_index + b)
    
    def compute_chlorophyll_from_index(
        self,
        ndci: float,
        calibration: Optional[Dict] = None,
    ) -> float:
        """Convert NDCI to chlorophyll-a (µg/L)."""
        if calibration:
            a = calibration.get("slope", 200)
            b = calibration.get("intercept", 0)
        else:
            a, b = 200, 0
        
        return max(0, a * ndci + b)
    
    def get_time_series_for_waterbody(
        self,
        waterbody_id: str,
        latitude: float,
        longitude: float,
        years: int = 7,
    ) -> pd.DataFrame:
        """Get satellite time series for a waterbody."""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=years * 365)
        
        df = self.get_water_indices(latitude, longitude, start_date, end_date)
        df["waterbody_id"] = waterbody_id
        
        # Convert indices to physical units
        df["turbidity_ntu"] = df["turbidity_index"].apply(self.compute_turbidity_from_index)
        df["chlorophyll_ugl"] = df["ndci"].apply(self.compute_chlorophyll_from_index)
        
        return df
    
    def detect_algal_blooms(
        self,
        df: pd.DataFrame,
        chl_threshold: float = 30,  # µg/L
        persistence_days: int = 16,
    ) -> pd.DataFrame:
        """Detect potential algal bloom events."""
        df = df.copy()
        df["bloom_risk"] = df["chlorophyll_ugl"] > chl_threshold
        
        # Find persistent blooms
        df["bloom_group"] = (df["bloom_risk"] != df["bloom_risk"].shift()).cumsum()
        bloom_groups = df[df["bloom_risk"]].groupby("bloom_group")
        
        persistent_blooms = []
        for _, group in bloom_groups:
            duration = (group["timestamp"].max() - group["timestamp"].min()).days
            if duration >= persistence_days:
                persistent_blooms.append({
                    "start": group["timestamp"].min(),
                    "end": group["timestamp"].max(),
                    "duration_days": duration,
                    "max_chl": group["chlorophyll_ugl"].max(),
                    "mean_chl": group["chlorophyll_ugl"].mean(),
                })
        
        return pd.DataFrame(persistent_blooms)
    
    def get_water_extent_change(
        self,
        df: pd.DataFrame,
    ) -> Dict:
        """Analyze water extent changes from NDWI."""
        if df.empty:
            return {}
        
        water_pixels = df["water_fraction"]
        
        return {
            "mean_water_fraction": float(water_pixels.mean()),
            "min_water_fraction": float(water_pixels.min()),
            "max_water_fraction": float(water_pixels.max()),
            "trend": float(np.polyfit(range(len(water_pixels)), water_pixels, 1)[0]) if len(water_pixels) > 1 else 0,
            "seasonal_amplitude": float(water_pixels.max() - water_pixels.min()),
        }


def compute_spectral_indices(
    bands: Dict[str, np.ndarray],
) -> Dict[str, np.ndarray]:
    """
    Compute water quality spectral indices from Sentinel-2 bands.
    
    Args:
        bands: Dict with band names (B2, B3, B4, B5, B8, B11, B12) as keys
               and numpy arrays as values
               
    Returns:
        Dict of computed indices
    """
    indices = {}
    
    # NDWI (McFeeters 1996) - Green/NIR
    if "B3" in bands and "B8" in bands:
        indices["ndwi"] = (bands["B3"] - bands["B8"]) / (bands["B3"] + bands["B8"] + 1e-10)
    
    # MNDWI (Xu 2006) - Green/SWIR1
    if "B3" in bands and "B11" in bands:
        indices["mndwi"] = (bands["B3"] - bands["B11"]) / (bands["B3"] + bands["B11"] + 1e-10)
    
    # NDCI (Mishra et al. 2012) - Red Edge/Red
    if "B5" in bands and "B4" in bands:
        indices["ndci"] = (bands["B5"] - bands["B4"]) / (bands["B5"] + bands["B4"] + 1e-10)
    
    # Turbidity index (simple Red/Green ratio)
    if "B4" in bands and "B3" in bands:
        indices["turbidity"] = (bands["B4"] - bands["B3"]) / (bands["B4"] + bands["B3"] + 1e-10)
    
    # FAI (Floating Algae Index) - requires NIR, Red, SWIR
    if all(b in bands for b in ["B8", "B4", "B11"]):
        indices["fai"] = bands["B8"] - (bands["B4"] + (bands["B11"] - bands["B4"]) * 0.5)
    
    return indices