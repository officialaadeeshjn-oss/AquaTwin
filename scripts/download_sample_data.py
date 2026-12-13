#!/usr/bin/env python3
"""
Download and prepare sample data for AquaTwin v2.
Creates 59 monitored water bodies & borewells across India (including 23 in/near Bengaluru)
with 7 years of synthetic multi-source records (2019-2026, full 5-year reference coverage).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


STATIONS_DATA = [
    # ==================== BENGALURU & KARNATAKA (23+2 sites) ====================
    {"id": "WB_JAKKASANDRA", "name": "Jakkasandra Lake", "water_body_type": "lake", "latitude": 12.9083, "longitude": 77.5925, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "Vrishabhavathi", "agency": "KSPCB", "area_sqkm": 0.12, "perimeter_km": 1.45, "profile": "moderate_lake"},
    {"id": "WB_BELLANDUR", "name": "Bellandur Lake", "water_body_type": "lake", "latitude": 12.9318, "longitude": 77.6792, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "KSPCB", "area_sqkm": 3.60, "perimeter_km": 9.20, "profile": "polluted_lake"},
    {"id": "WB_KAIKONDRAHALLI", "name": "Kaikondrahalli Lake", "water_body_type": "lake", "latitude": 12.9212, "longitude": 77.6968, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "KSPCB", "area_sqkm": 0.20, "perimeter_km": 1.80, "profile": "clean_lake"},
    {"id": "WB_SANAKAYANAHALLI", "name": "Sankey Tank", "water_body_type": "lake", "latitude": 13.0067, "longitude": 77.5580, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "Vrishabhavathi", "agency": "KSPCB", "area_sqkm": 0.37, "perimeter_km": 3.20, "profile": "clean_lake"},
    {"id": "WB_ULSOOR", "name": "Ulsoor Lake", "water_body_type": "lake", "latitude": 12.9789, "longitude": 77.6162, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "KSPCB", "area_sqkm": 0.50, "perimeter_km": 3.50, "profile": "moderate_lake"},
    {"id": "WB_HEBBAL", "name": "Hebbal Lake", "water_body_type": "lake", "latitude": 13.0475, "longitude": 77.5913, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Ponnaiyar", "sub_basin": "Hebbal-Nagavara", "agency": "KSPCB", "area_sqkm": 0.75, "perimeter_km": 4.10, "profile": "moderate_lake"},
    {"id": "WB_MADIWALA", "name": "Madiwala Lake", "water_body_type": "lake", "latitude": 12.9056, "longitude": 77.6164, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "KSPCB", "area_sqkm": 1.14, "perimeter_km": 4.80, "profile": "moderate_lake"},
    {"id": "WB_AGARA", "name": "Agara Lake", "water_body_type": "lake", "latitude": 12.9218, "longitude": 77.6416, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "KSPCB", "area_sqkm": 0.40, "perimeter_km": 2.90, "profile": "moderate_lake"},
    {"id": "WB_VARTHUR", "name": "Varthur Lake", "water_body_type": "lake", "latitude": 12.9465, "longitude": 77.7418, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "KSPCB", "area_sqkm": 1.80, "perimeter_km": 6.40, "profile": "polluted_lake"},
    {"id": "WB_PUTTENAHALLI", "name": "Puttenahalli Lake (JP Nagar)", "water_body_type": "lake", "latitude": 12.8913, "longitude": 77.5865, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "Vrishabhavathi", "agency": "KSPCB", "area_sqkm": 0.06, "perimeter_km": 1.10, "profile": "clean_lake"},
    {"id": "WB_YELAHANKA", "name": "Yelahanka Lake", "water_body_type": "lake", "latitude": 13.1045, "longitude": 77.6062, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Ponnaiyar", "sub_basin": "Hebbal-Nagavara", "agency": "KSPCB", "area_sqkm": 1.20, "perimeter_km": 4.60, "profile": "moderate_lake"},
    {"id": "WB_RACHENAHALLI", "name": "Rachenahalli Lake", "water_body_type": "lake", "latitude": 13.0631, "longitude": 77.6189, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Ponnaiyar", "sub_basin": "Hebbal-Nagavara", "agency": "KSPCB", "area_sqkm": 0.52, "perimeter_km": 3.10, "profile": "clean_lake"},
    {"id": "WB_NAGAVARA", "name": "Nagavara Lake", "water_body_type": "lake", "latitude": 13.0439, "longitude": 77.6122, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Ponnaiyar", "sub_basin": "Hebbal-Nagavara", "agency": "KSPCB", "area_sqkm": 0.30, "perimeter_km": 2.40, "profile": "moderate_lake"},
    {"id": "WB_LALBAGH", "name": "Lalbagh Lake", "water_body_type": "lake", "latitude": 12.9482, "longitude": 77.5848, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "KSPCB", "area_sqkm": 0.16, "perimeter_km": 1.70, "profile": "clean_lake"},
    {"id": "WB_HESARAGHATTA", "name": "Hesaraghatta Reservoir", "water_body_type": "reservoir", "latitude": 13.1394, "longitude": 77.4795, "state": "Karnataka", "district": "Bengaluru Rural", "basin": "Cauvery", "sub_basin": "Arkavathi", "agency": "KSPCB", "area_sqkm": 4.40, "perimeter_km": 11.2, "profile": "clean_lake"},
    {"id": "WB_VRISHABHAVATHI", "name": "Vrishabhavathi River (Kengeri)", "water_body_type": "river", "latitude": 12.9141, "longitude": 77.4848, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "Vrishabhavathi", "agency": "KSPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "WB_ARKAVATHI_TG", "name": "Arkavathi River (TG Halli)", "water_body_type": "river", "latitude": 12.9630, "longitude": 77.3385, "state": "Karnataka", "district": "Ramanagara", "basin": "Cauvery", "sub_basin": "Arkavathi", "agency": "KSPCB", "area_sqkm": None, "perimeter_km": None, "profile": "clean_river"},
    {"id": "BW_JAKKASANDRA", "name": "Jakkasandra Community Borewell", "water_body_type": "borewell", "latitude": 12.9112, "longitude": 77.5951, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "Vrishabhavathi", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "borewell"},
    {"id": "BW_BELLANDUR", "name": "Bellandur Deep Borewell #2", "water_body_type": "borewell", "latitude": 12.9365, "longitude": 77.6845, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "borewell"},
    {"id": "BW_WHITEFIELD", "name": "Whitefield Industrial Borewell", "water_body_type": "borewell", "latitude": 12.9698, "longitude": 77.7499, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Ponnaiyar", "sub_basin": "Pinakini", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "high_fluoride_borewell"},
    {"id": "BW_YELAHANKA", "name": "Yelahanka North Borewell", "water_body_type": "borewell", "latitude": 13.1007, "longitude": 77.5963, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Ponnaiyar", "sub_basin": "Hebbal-Nagavara", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "borewell"},
    {"id": "BW_PEENYA", "name": "Peenya Industrial Borewell", "water_body_type": "borewell", "latitude": 13.0285, "longitude": 77.5197, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "Arkavathi", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "high_fluoride_borewell"},
    {"id": "BW_ECITY", "name": "Electronic City Borewell", "water_body_type": "borewell", "latitude": 12.8452, "longitude": 77.6602, "state": "Karnataka", "district": "Bengaluru Urban", "basin": "Cauvery", "sub_basin": "KC Valley", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "borewell"},
    {"id": "WB_CAUVERY_KRS", "name": "Cauvery at KRS Dam (Mandya)", "water_body_type": "reservoir", "latitude": 12.4244, "longitude": 76.5761, "state": "Karnataka", "district": "Mandya", "basin": "Cauvery", "sub_basin": "Upper Cauvery", "agency": "CPCB", "area_sqkm": 129.0, "perimeter_km": 52.0, "profile": "clean_river"},
    {"id": "WB_TUNGABHADRA", "name": "Tungabhadra at Hospet", "water_body_type": "river", "latitude": 15.2689, "longitude": 76.3909, "state": "Karnataka", "district": "Vijayanagara", "basin": "Krishna", "sub_basin": "Tungabhadra", "agency": "KSPCB", "area_sqkm": None, "perimeter_km": None, "profile": "clean_river"},

    # ==================== NORTH INDIA ====================
    {"id": "WB_YAMUNA_OKHLA", "name": "Yamuna at Delhi (Okhla)", "water_body_type": "river", "latitude": 28.5355, "longitude": 77.2950, "state": "Delhi", "district": "South Delhi", "basin": "Ganga", "sub_basin": "Yamuna", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "WB_YAMUNA_WAZIRABAD", "name": "Yamuna at Wazirabad (Delhi)", "water_body_type": "river", "latitude": 28.7160, "longitude": 77.2320, "state": "Delhi", "district": "North Delhi", "basin": "Ganga", "sub_basin": "Yamuna", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "moderate_lake"},
    {"id": "BW_DWARKA_DELHI", "name": "Dwarka Sector 12 Borewell", "water_body_type": "borewell", "latitude": 28.5921, "longitude": 77.0460, "state": "Delhi", "district": "South West Delhi", "basin": "Ganga", "sub_basin": "Yamuna", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "high_fluoride_borewell"},
    {"id": "WB_GANGA_HARIDWAR", "name": "Ganga at Haridwar", "water_body_type": "river", "latitude": 29.9457, "longitude": 78.1642, "state": "Uttarakhand", "district": "Haridwar", "basin": "Ganga", "sub_basin": "Upper Ganga", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "clean_river"},
    {"id": "WB_NAINI_LAKE", "name": "Naini Lake (Nainital)", "water_body_type": "lake", "latitude": 29.3803, "longitude": 79.4636, "state": "Uttarakhand", "district": "Nainital", "basin": "Ganga", "sub_basin": "Ramganga", "agency": "CPCB", "area_sqkm": 0.48, "perimeter_km": 3.60, "profile": "clean_lake"},
    {"id": "WB_DAL_LAKE", "name": "Dal Lake (Srinagar)", "water_body_type": "lake", "latitude": 34.1095, "longitude": 74.8726, "state": "Jammu and Kashmir", "district": "Srinagar", "basin": "Indus", "sub_basin": "Jhelum", "agency": "CPCB", "area_sqkm": 18.0, "perimeter_km": 15.5, "profile": "moderate_lake"},
    {"id": "WB_GANGA_KANPUR", "name": "Ganga at Kanpur (Jajmau)", "water_body_type": "river", "latitude": 26.4499, "longitude": 80.3319, "state": "Uttar Pradesh", "district": "Kanpur Nagar", "basin": "Ganga", "sub_basin": "Middle Ganga", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "WB_GANGA_VARANASI", "name": "Ganga at Varanasi", "water_body_type": "river", "latitude": 25.3176, "longitude": 83.0056, "state": "Uttar Pradesh", "district": "Varanasi", "basin": "Ganga", "sub_basin": "Middle Ganga", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "moderate_lake"},
    {"id": "WB_GOMTI_LUCKNOW", "name": "Gomti at Lucknow", "water_body_type": "river", "latitude": 26.8550, "longitude": 80.9462, "state": "Uttar Pradesh", "district": "Lucknow", "basin": "Ganga", "sub_basin": "Gomti", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "BW_KANPUR_JAJMAU", "name": "Jajmau Aquifer Borewell", "water_body_type": "borewell", "latitude": 26.4320, "longitude": 80.3880, "state": "Uttar Pradesh", "district": "Kanpur Nagar", "basin": "Ganga", "sub_basin": "Ganga", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "high_arsenic_borewell"},
    {"id": "WB_SUTLEJ_LUDHIANA", "name": "Sutlej at Ludhiana (Buddha Nallah)", "water_body_type": "river", "latitude": 30.9331, "longitude": 75.8573, "state": "Punjab", "district": "Ludhiana", "basin": "Indus", "sub_basin": "Sutlej", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},

    # ==================== WEST & CENTRAL INDIA ====================
    {"id": "WB_PICHOLA", "name": "Lake Pichola (Udaipur)", "water_body_type": "lake", "latitude": 24.5720, "longitude": 73.6790, "state": "Rajasthan", "district": "Udaipur", "basin": "Mahi", "sub_basin": "Berach", "agency": "CPCB", "area_sqkm": 6.96, "perimeter_km": 11.2, "profile": "clean_lake"},
    {"id": "BW_JAIPUR_SANGANER", "name": "Sanganer Borewell (Jaipur)", "water_body_type": "borewell", "latitude": 26.8195, "longitude": 75.7985, "state": "Rajasthan", "district": "Jaipur", "basin": "Banas", "sub_basin": "Amanishah", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "high_fluoride_borewell"},
    {"id": "WB_POWAI_MUMBAI", "name": "Powai Lake (Mumbai)", "water_body_type": "lake", "latitude": 19.1268, "longitude": 72.9056, "state": "Maharashtra", "district": "Mumbai Suburban", "basin": "West Flowing", "sub_basin": "Mithi", "agency": "MPCB", "area_sqkm": 2.10, "perimeter_km": 6.60, "profile": "moderate_lake"},
    {"id": "WB_MITHI_MUMBAI", "name": "Mithi River (Mumbai)", "water_body_type": "river", "latitude": 19.0695, "longitude": 72.8740, "state": "Maharashtra", "district": "Mumbai", "basin": "West Flowing", "sub_basin": "Mithi", "agency": "MPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "WB_GODAVARI_NASHIK", "name": "Godavari at Nashik", "water_body_type": "river", "latitude": 20.0059, "longitude": 73.7897, "state": "Maharashtra", "district": "Nashik", "basin": "Godavari", "sub_basin": "Upper Godavari", "agency": "MPCB", "area_sqkm": None, "perimeter_km": None, "profile": "moderate_lake"},
    {"id": "WB_MULAMUTHA_PUNE", "name": "Mula-Mutha River (Pune)", "water_body_type": "river", "latitude": 18.5290, "longitude": 73.8740, "state": "Maharashtra", "district": "Pune", "basin": "Krishna", "sub_basin": "Bhima", "agency": "MPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "WB_SABARMATI_AHM", "name": "Sabarmati at Ahmedabad", "water_body_type": "river", "latitude": 23.0225, "longitude": 72.5714, "state": "Gujarat", "district": "Ahmedabad", "basin": "Sabarmati", "sub_basin": "Sabarmati", "agency": "GPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "WB_NARMADA_BHARUCH", "name": "Narmada at Bharuch", "water_body_type": "river", "latitude": 21.7051, "longitude": 72.9959, "state": "Gujarat", "district": "Bharuch", "basin": "Narmada", "sub_basin": "Lower Narmada", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "clean_river"},
    {"id": "WB_BHOJTAL_BHOPAL", "name": "Upper Lake / Bhojtal (Bhopal)", "water_body_type": "lake", "latitude": 23.2487, "longitude": 77.3812, "state": "Madhya Pradesh", "district": "Bhopal", "basin": "Ganga", "sub_basin": "Betwa", "agency": "MPPCB", "area_sqkm": 31.0, "perimeter_km": 32.0, "profile": "clean_lake"},
    {"id": "WB_NARMADA_JABALPUR", "name": "Narmada at Jabalpur (Bhedaghat)", "water_body_type": "river", "latitude": 23.1280, "longitude": 79.8050, "state": "Madhya Pradesh", "district": "Jabalpur", "basin": "Narmada", "sub_basin": "Upper Narmada", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "clean_river"},

    # ==================== SOUTH INDIA (OUTSIDE BENGALURU) ====================
    {"id": "WB_HUSSAIN_SAGAR", "name": "Hussain Sagar (Hyderabad)", "water_body_type": "lake", "latitude": 17.4239, "longitude": 78.4738, "state": "Telangana", "district": "Hyderabad", "basin": "Krishna", "sub_basin": "Musi", "agency": "TSPCB", "area_sqkm": 5.70, "perimeter_km": 11.4, "profile": "polluted_lake"},
    {"id": "WB_MUSI_HYD", "name": "Musi River (Hyderabad)", "water_body_type": "river", "latitude": 17.3670, "longitude": 78.5120, "state": "Telangana", "district": "Hyderabad", "basin": "Krishna", "sub_basin": "Musi", "agency": "TSPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "BW_PATANCHERU", "name": "Patancheru Borewell (Hyderabad)", "water_body_type": "borewell", "latitude": 17.5326, "longitude": 78.2642, "state": "Telangana", "district": "Sangareddy", "basin": "Godavari", "sub_basin": "Manjira", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "high_fluoride_borewell"},
    {"id": "WB_KRISHNA_VJW", "name": "Krishna at Vijayawada", "water_body_type": "river", "latitude": 16.5062, "longitude": 80.6480, "state": "Andhra Pradesh", "district": "NTR", "basin": "Krishna", "sub_basin": "Lower Krishna", "agency": "APPCB", "area_sqkm": None, "perimeter_km": None, "profile": "clean_river"},
    {"id": "WB_ADYAR_CHENNAI", "name": "Adyar River (Chennai)", "water_body_type": "river", "latitude": 13.0110, "longitude": 80.2410, "state": "Tamil Nadu", "district": "Chennai", "basin": "East Flowing", "sub_basin": "Adyar", "agency": "TNPCB", "area_sqkm": None, "perimeter_km": None, "profile": "polluted_river"},
    {"id": "WB_CHEMBARAMBAKKAM", "name": "Chembarambakkam Reservoir", "water_body_type": "reservoir", "latitude": 13.0124, "longitude": 80.0588, "state": "Tamil Nadu", "district": "Kanchipuram", "basin": "East Flowing", "sub_basin": "Adyar", "agency": "TNPCB", "area_sqkm": 25.5, "perimeter_km": 24.0, "profile": "clean_lake"},
    {"id": "WB_CAUVERY_ERODE", "name": "Cauvery at Erode", "water_body_type": "river", "latitude": 11.3410, "longitude": 77.7172, "state": "Tamil Nadu", "district": "Erode", "basin": "Cauvery", "sub_basin": "Lower Cauvery", "agency": "TNPCB", "area_sqkm": None, "perimeter_km": None, "profile": "moderate_lake"},
    {"id": "WB_VEMBANAD", "name": "Vembanad Lake (Kochi)", "water_body_type": "lake", "latitude": 9.6226, "longitude": 76.4103, "state": "Kerala", "district": "Alappuzha", "basin": "West Flowing", "sub_basin": "Vembanad", "agency": "KSPCB_KL", "area_sqkm": 2033.0, "perimeter_km": 96.0, "profile": "moderate_lake"},
    {"id": "WB_PERIYAR_ELOOR", "name": "Periyar River (Eloor)", "water_body_type": "river", "latitude": 10.0750, "longitude": 76.2980, "state": "Kerala", "district": "Ernakulam", "basin": "West Flowing", "sub_basin": "Periyar", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "moderate_lake"},

    # ==================== EAST & NORTHEAST INDIA ====================
    {"id": "WB_CHILIKA", "name": "Chilika Lake (Odisha)", "water_body_type": "lake", "latitude": 19.7056, "longitude": 85.3181, "state": "Odisha", "district": "Puri", "basin": "Mahanadi", "sub_basin": "Chilika", "agency": "OSPCB", "area_sqkm": 1100.0, "perimeter_km": 160.0, "profile": "clean_lake"},
    {"id": "WB_MAHANADI_CUTTACK", "name": "Mahanadi at Cuttack", "water_body_type": "river", "latitude": 20.4780, "longitude": 85.8830, "state": "Odisha", "district": "Cuttack", "basin": "Mahanadi", "sub_basin": "Lower Mahanadi", "agency": "OSPCB", "area_sqkm": None, "perimeter_km": None, "profile": "clean_river"},
    {"id": "WB_HOOGHLY_KOLKATA", "name": "Hooghly at Kolkata", "water_body_type": "river", "latitude": 22.5726, "longitude": 88.3430, "state": "West Bengal", "district": "Kolkata", "basin": "Ganga", "sub_basin": "Hooghly", "agency": "WBPCB", "area_sqkm": None, "perimeter_km": None, "profile": "moderate_lake"},
    {"id": "BW_NADIA_ARSENIC", "name": "Nadia Aquifer Borewell", "water_body_type": "borewell", "latitude": 23.4710, "longitude": 88.5565, "state": "West Bengal", "district": "Nadia", "basin": "Ganga", "sub_basin": "Bhagirathi", "agency": "CGWB", "area_sqkm": None, "perimeter_km": None, "profile": "high_arsenic_borewell"},
    {"id": "WB_BRAHMAPUTRA_GHY", "name": "Brahmaputra at Guwahati", "water_body_type": "river", "latitude": 26.1912, "longitude": 91.7450, "state": "Assam", "district": "Kamrup Metropolitan", "basin": "Brahmaputra", "sub_basin": "Lower Brahmaputra", "agency": "CPCB", "area_sqkm": None, "perimeter_km": None, "profile": "clean_river"},
]


PROFILES = {
    "clean_lake": {
        "ph": (7.2, 0.25, ""), "tds": (280, 50, "mg/L"), "turbidity": (3.2, 1.5, "NTU"),
        "fluoride": (0.5, 0.15, "mg/L"), "arsenic": (0.004, 0.002, "mg/L"),
        "nitrate": (16, 6, "mg/L"), "iron": (0.22, 0.10, "mg/L"),
        "manganese": (0.04, 0.02, "mg/L"), "total_hardness": (175, 25, "mg/L CaCO3"),
        "chloride": (95, 20, "mg/L"), "sulfate": (70, 15, "mg/L"),
        "dissolved_oxygen": (6.2, 0.8, "mg/L"), "bod": (3.5, 1.5, "mg/L"),
        "cod": (12, 4, "mg/L"), "ammonia": (0.35, 0.15, "mg/L"),
        "phosphate": (0.06, 0.03, "mg/L"), "total_coliform": (1800, 900, "MPN/100ml"),
        "e_coli": (450, 250, "MPN/100ml"), "chlorophyll_a": (14, 6, "µg/L"),
    },
    "moderate_lake": {
        "ph": (7.3, 0.3, ""), "tds": (440, 75, "mg/L"), "turbidity": (8.5, 4.0, "NTU"),
        "fluoride": (0.75, 0.2, "mg/L"), "arsenic": (0.007, 0.003, "mg/L"),
        "nitrate": (30, 10, "mg/L"), "iron": (0.38, 0.15, "mg/L"),
        "manganese": (0.08, 0.03, "mg/L"), "total_hardness": (250, 35, "mg/L CaCO3"),
        "chloride": (165, 35, "mg/L"), "sulfate": (115, 25, "mg/L"),
        "dissolved_oxygen": (4.1, 1.0, "mg/L"), "bod": (10.5, 4.5, "mg/L"),
        "cod": (26, 9, "mg/L"), "ammonia": (1.1, 0.45, "mg/L"),
        "phosphate": (0.15, 0.06, "mg/L"), "total_coliform": (12000, 5000, "MPN/100ml"),
        "e_coli": (5500, 2500, "MPN/100ml"), "chlorophyll_a": (28, 12, "µg/L"),
    },
    "polluted_lake": {
        "ph": (7.6, 0.35, ""), "tds": (660, 110, "mg/L"), "turbidity": (24, 10, "NTU"),
        "fluoride": (1.05, 0.25, "mg/L"), "arsenic": (0.012, 0.005, "mg/L"),
        "nitrate": (52, 16, "mg/L"), "iron": (0.78, 0.3, "mg/L"),
        "manganese": (0.16, 0.06, "mg/L"), "total_hardness": (350, 50, "mg/L CaCO3"),
        "chloride": (265, 55, "mg/L"), "sulfate": (185, 40, "mg/L"),
        "dissolved_oxygen": (2.1, 0.9, "mg/L"), "bod": (26, 10, "mg/L"),
        "cod": (58, 20, "mg/L"), "ammonia": (3.2, 1.2, "mg/L"),
        "phosphate": (0.45, 0.18, "mg/L"), "total_coliform": (55000, 22000, "MPN/100ml"),
        "e_coli": (24000, 10000, "MPN/100ml"), "chlorophyll_a": (52, 20, "µg/L"),
    },
    "clean_river": {
        "ph": (7.5, 0.25, ""), "tds": (190, 45, "mg/L"), "turbidity": (12, 8, "NTU"),
        "fluoride": (0.45, 0.15, "mg/L"), "arsenic": (0.003, 0.002, "mg/L"),
        "nitrate": (10, 5, "mg/L"), "iron": (0.25, 0.12, "mg/L"),
        "manganese": (0.04, 0.02, "mg/L"), "total_hardness": (140, 30, "mg/L CaCO3"),
        "chloride": (45, 15, "mg/L"), "sulfate": (55, 18, "mg/L"),
        "dissolved_oxygen": (7.2, 0.8, "mg/L"), "bod": (2.4, 1.0, "mg/L"),
        "cod": (9, 4, "mg/L"), "ammonia": (0.25, 0.12, "mg/L"),
        "phosphate": (0.05, 0.02, "mg/L"), "total_coliform": (1400, 700, "MPN/100ml"),
        "e_coli": (300, 180, "MPN/100ml"), "chlorophyll_a": (4, 2, "µg/L"),
    },
    "polluted_river": {
        "ph": (7.5, 0.35, ""), "tds": (540, 100, "mg/L"), "turbidity": (30, 15, "NTU"),
        "fluoride": (0.85, 0.25, "mg/L"), "arsenic": (0.011, 0.005, "mg/L"),
        "nitrate": (42, 14, "mg/L"), "iron": (0.85, 0.35, "mg/L"),
        "manganese": (0.14, 0.06, "mg/L"), "total_hardness": (290, 50, "mg/L CaCO3"),
        "chloride": (210, 50, "mg/L"), "sulfate": (160, 35, "mg/L"),
        "dissolved_oxygen": (2.3, 1.0, "mg/L"), "bod": (24, 10, "mg/L"),
        "cod": (55, 22, "mg/L"), "ammonia": (2.8, 1.2, "mg/L"),
        "phosphate": (0.35, 0.14, "mg/L"), "total_coliform": (48000, 20000, "MPN/100ml"),
        "e_coli": (22000, 9000, "MPN/100ml"), "chlorophyll_a": (12, 6, "µg/L"),
    },
    "borewell": {
        "ph": (7.3, 0.25, ""), "tds": (680, 140, "mg/L"), "turbidity": (1.5, 0.8, "NTU"),
        "fluoride": (1.15, 0.35, "mg/L"), "arsenic": (0.009, 0.005, "mg/L"),
        "nitrate": (48, 15, "mg/L"), "iron": (0.48, 0.2, "mg/L"),
        "manganese": (0.10, 0.04, "mg/L"), "total_hardness": (380, 70, "mg/L CaCO3"),
        "chloride": (240, 60, "mg/L"), "sulfate": (175, 40, "mg/L"),
        "dissolved_oxygen": (3.5, 0.7, "mg/L"), "bod": (1.5, 0.6, "mg/L"),
        "cod": (5.5, 2.0, "mg/L"), "ammonia": (0.20, 0.10, "mg/L"),
        "phosphate": (0.04, 0.02, "mg/L"), "total_coliform": (25, 20, "MPN/100ml"),
        "e_coli": (4, 6, "MPN/100ml"),
    },
    "high_fluoride_borewell": {
        "ph": (7.7, 0.25, ""), "tds": (920, 180, "mg/L"), "turbidity": (2.0, 1.0, "NTU"),
        "fluoride": (2.1, 0.55, "mg/L"), "arsenic": (0.011, 0.005, "mg/L"),
        "nitrate": (68, 20, "mg/L"), "iron": (0.55, 0.25, "mg/L"),
        "manganese": (0.13, 0.05, "mg/L"), "total_hardness": (460, 85, "mg/L CaCO3"),
        "chloride": (310, 75, "mg/L"), "sulfate": (220, 50, "mg/L"),
        "dissolved_oxygen": (3.1, 0.7, "mg/L"), "bod": (1.8, 0.7, "mg/L"),
        "cod": (6.5, 2.5, "mg/L"), "ammonia": (0.25, 0.12, "mg/L"),
        "phosphate": (0.05, 0.02, "mg/L"), "total_coliform": (30, 25, "MPN/100ml"),
        "e_coli": (5, 7, "MPN/100ml"),
    },
    "high_arsenic_borewell": {
        "ph": (7.2, 0.25, ""), "tds": (760, 150, "mg/L"), "turbidity": (2.4, 1.1, "NTU"),
        "fluoride": (0.95, 0.30, "mg/L"), "arsenic": (0.045, 0.018, "mg/L"),
        "nitrate": (42, 14, "mg/L"), "iron": (1.2, 0.45, "mg/L"),
        "manganese": (0.22, 0.08, "mg/L"), "total_hardness": (360, 65, "mg/L CaCO3"),
        "chloride": (220, 55, "mg/L"), "sulfate": (140, 35, "mg/L"),
        "dissolved_oxygen": (2.6, 0.6, "mg/L"), "bod": (1.9, 0.8, "mg/L"),
        "cod": (7.0, 2.5, "mg/L"), "ammonia": (0.35, 0.15, "mg/L"),
        "phosphate": (0.06, 0.02, "mg/L"), "total_coliform": (28, 22, "MPN/100ml"),
        "e_coli": (4, 6, "MPN/100ml"),
    },
}


def create_sample_waterbodies() -> gpd.GeoDataFrame:
    """Create India-wide + Bengaluru monitoring stations & borewells."""
    rows = []
    for st in STATIONS_DATA:
        row = {k: v for k, v in st.items() if k != "profile"}
        row["is_active"] = True
        rows.append(row)
    return gpd.GeoDataFrame(
        rows,
        geometry=[Point(s["longitude"], s["latitude"]) for s in rows],
        crs="EPSG:4326",
    )


def generate_sample_records(stations_gdf: gpd.GeoDataFrame, years: int = 7) -> pd.DataFrame:
    """Generate 7 years of synthetic water quality records across all stations."""
    np.random.seed(42)
    end_date = datetime.now()
    start_date = end_date - timedelta(days=years * 365)

    profile_map = {s["id"]: s["profile"] for s in STATIONS_DATA}
    records = []

    for _, station in stations_gdf.iterrows():
        wb_id = station["id"]
        profile_name = profile_map.get(wb_id, "moderate_lake")
        config = PROFILES[profile_name]

        n_records = 96  # ~monthly over 7+ years
        dates = pd.date_range(start_date, end_date, periods=n_records)

        for param, (mean, std, unit) in config.items():
            for date in dates:
                month = date.month
                seasonal_factor = 1.0
                if param in ("nitrate", "phosphate", "ammonia") and month in (6, 7, 8, 9):
                    seasonal_factor = 1.35
                elif param == "turbidity" and month in (6, 7, 8, 9):
                    seasonal_factor = 1.65
                elif param == "dissolved_oxygen" and month in (4, 5, 6):
                    seasonal_factor = 0.85
                elif param in ("bod", "cod") and month in (6, 7, 8, 9):
                    seasonal_factor = 1.25
                elif param == "chlorophyll_a" and month in (3, 4, 5):
                    seasonal_factor = 1.4

                value = max(0.0, float(np.random.normal(mean * seasonal_factor, std)))
                if param == "ph":
                    value = float(np.clip(value, 5.2, 9.5))

                tier_rand = np.random.random()
                if tier_rand < 0.78:
                    tier, confidence = "measured", 0.95
                elif tier_rand < 0.95:
                    tier, confidence = "satellite_derived", 0.75
                else:
                    tier, confidence = "interpolated", 0.55

                records.append({
                    "waterbody_id": wb_id,
                    "parameter": param,
                    "value": round(value, 3),
                    "unit": unit,
                    "timestamp": date,
                    "tier": tier,
                    "confidence": confidence,
                    "source": station["agency"],
                    "station_id": wb_id,
                })

    df = pd.DataFrame(records)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df


def save_sample_data():
    """Generate and save all India-wide + Bengaluru sample data."""
    output_dir = Path("sample_data")
    output_dir.mkdir(exist_ok=True)

    logger.info("Creating India-wide + Bengaluru waterbodies & borewells...")
    stations_gdf = create_sample_waterbodies()
    stations_gdf.to_parquet(output_dir / "waterbodies.parquet")
    logger.info(f"Saved {len(stations_gdf)} waterbodies")

    logger.info("Generating 7-year water quality records...")
    records_df = generate_sample_records(stations_gdf, years=7)
    records_df.to_parquet(output_dir / "records.parquet")
    logger.info(f"Saved {len(records_df)} records")

    metadata = {
        "created_at": datetime.now().isoformat(),
        "stations_count": len(stations_gdf),
        "records_count": len(records_df),
        "years": 7,
        "states_covered": sorted(stations_gdf["state"].unique().tolist()),
        "bengaluru_count": int((stations_gdf["district"].str.contains("Bengaluru", na=False)).sum()),
        "borewells_count": int((stations_gdf["water_body_type"] == "borewell").sum()),
        "stations": stations_gdf[["id", "name", "water_body_type", "state", "district"]].to_dict(orient="records"),
        "parameters": sorted(records_df["parameter"].unique().tolist()),
        "note": "Synthetic 7-year multi-station demo corpus calibrated to CPCB/KSPCB/CGWB profiles.",
    }

    with open(output_dir / "metadata.json", "w") as f:
        json.dump(metadata, f, indent=2, default=str)

    logger.info("Sample data created successfully!")


if __name__ == "__main__":
    save_sample_data()
