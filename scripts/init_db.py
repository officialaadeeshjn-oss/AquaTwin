#!/usr/bin/env python3
"""
Database initialization script for AquaTwin v2.
Creates tables and loads initial data.
"""
from __future__ import annotations

import logging
from pathlib import Path

from backend.services.data_service import DataService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def init_database():
    """Initialize database with sample data."""
    logger.info("Initializing AquaTwin database...")
    
    # This will create sample data if not exists
    data_service = DataService()
    
    logger.info(f"Loaded {len(data_service.stations_gdf)} waterbodies")
    logger.info(f"Loaded {len(data_service.records_df)} records")
    
    # Verify data
    stations = data_service.get_stations(limit=100)
    logger.info(f"Total stations: {stations.total}")
    
    for station in stations.stations[:5]:
        logger.info(f"  - {station.name} ({station.id})")
    
    logger.info("Database initialization complete!")


if __name__ == "__main__":
    init_database()