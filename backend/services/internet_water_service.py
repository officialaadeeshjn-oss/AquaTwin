"""
Live Internet Waterbody, Borewell & Hydro-Climate Discovery Service.
Queries public internet APIs (OSM Nominatim, OSM Overpass, Water Quality Portal, Open-Meteo)
concurrently with caching and graceful offline fallback.
"""
from __future__ import annotations

import logging
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger(__name__)


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    )
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class InternetWaterService:
    """Fetches real-time waterbody, borewell, WQP lab, and climate data from public internet APIs."""

    CACHE_TTL_SECONDS = 900  # 15 minutes
    HEADERS = {"User-Agent": "AquaTwin-v2/2.0 (water-digital-twin)"}

    def __init__(self):
        self._cache: Dict[Tuple[float, float, int], Tuple[float, Dict[str, Any]]] = {}

    def discover_at_pin(
        self,
        lat: float,
        lng: float,
        radius_km: float = 10.0,
        years: int = 5,
    ) -> Dict[str, Any]:
        """Query public internet sources concurrently for a pinned coordinate."""
        cache_key = (round(lat, 3), round(lng, 3), int(years))
        now = time.time()
        if cache_key in self._cache:
            ts, cached = self._cache[cache_key]
            if now - ts < self.CACHE_TTL_SECONDS:
                return cached

        if os.getenv("AQUATWIN_OFFLINE", "").lower() in ("1", "true", "yes"):
            return self._offline_payload(lat, lng)

        pool = ThreadPoolExecutor(max_workers=5)
        try:
            f_geo = pool.submit(self._fetch_nominatim, lat, lng)
            f_photon = pool.submit(self._fetch_photon_water_and_borewells, lat, lng, radius_km)
            f_osm = pool.submit(self._fetch_overpass_water_and_borewells, lat, lng, min(radius_km, 8.0))
            f_wqp = pool.submit(self._fetch_wqp_stations_and_records, lat, lng, min(radius_km, 25.0), years)
            f_wx = pool.submit(self._fetch_open_meteo_5yr, lat, lng, years)

            wait_futures([f_geo, f_photon, f_osm, f_wqp, f_wx], timeout=5.5)

            geo_res = f_geo.result() if f_geo.done() else {
                "place_name": f"Location ({lat:.4f}, {lng:.4f})",
                "address": {},
                "status": {"source": "OSM Nominatim", "status": "unavailable", "items_found": 0, "note": "Timed out (>5.5s)"},
            }
            photon_res = f_photon.result() if f_photon.done() else {
                "waterbodies": [], "borewells": [],
                "status": {"source": "OSM Photon (Live)", "status": "unavailable", "items_found": 0, "note": "Timed out (>5.5s)"},
            }
            osm_res = f_osm.result() if f_osm.done() else {
                "waterbodies": [], "borewells": [],
                "status": {"source": "OSM Overpass", "status": "unavailable", "items_found": 0, "note": "Timed out (>5.5s)"},
            }
            wqp_res = f_wqp.result() if f_wqp.done() else {
                "stations": [], "records": [],
                "status": {"source": "Water Quality Portal (USGS/EPA)", "status": "unavailable", "items_found": 0, "note": "Timed out (>5.5s)"},
            }
            wx_res = f_wx.result() if f_wx.done() else {
                "climate": {},
                "status": {"source": "Open-Meteo 5-Yr Climate", "status": "unavailable", "items_found": 0, "note": "Timed out (>5.5s)"},
            }
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

        # Merge Photon + Overpass deduplicating by normalized name + type
        merged_wbs = self._merge_discovered(photon_res["waterbodies"], osm_res["waterbodies"], lat, lng)
        merged_bws = self._merge_discovered(photon_res["borewells"], osm_res["borewells"], lat, lng)

        statuses = [
            geo_res["status"],
            photon_res["status"],
            osm_res["status"],
            wqp_res["status"],
            wx_res["status"],
        ]

        payload = {
            "place_name": geo_res["place_name"],
            "address": geo_res["address"],
            "waterbodies": merged_wbs,
            "borewells": merged_bws,
            "wqp_stations": wqp_res["stations"],
            "wqp_records": wqp_res["records"],
            "climate_5yr": wx_res["climate"],
            "sources_status": statuses,
        }
        self._cache[cache_key] = (now, payload)
        return payload

    def _offline_payload(self, lat: float, lng: float) -> Dict[str, Any]:
        return {
            "place_name": f"Pinned Location ({lat:.4f}, {lng:.4f})",
            "address": {},
            "waterbodies": [],
            "borewells": [],
            "wqp_stations": [],
            "wqp_records": [],
            "climate_5yr": {},
            "sources_status": [
                {"source": "Offline Mode", "status": "unavailable", "items_found": 0, "note": "AQUATWIN_OFFLINE enabled"}
            ],
        }

    def _fetch_nominatim(self, lat: float, lng: float) -> Dict[str, Any]:
        """Reverse geocode via OpenStreetMap Nominatim."""
        try:
            resp = requests.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={"format": "jsonv2", "lat": lat, "lon": lng, "zoom": 14, "addressdetails": 1},
                headers=self.HEADERS,
                timeout=(2.0, 2.5),
            )
            if resp.status_code == 200:
                data = resp.json()
                addr = data.get("address", {})
                display = data.get("display_name") or f"Location ({lat:.4f}, {lng:.4f})"
                short_parts = [
                    addr.get("suburb") or addr.get("neighbourhood") or addr.get("village") or addr.get("town"),
                    addr.get("city") or addr.get("state_district") or addr.get("county"),
                    addr.get("state"),
                ]
                place_name = ", ".join([p for p in short_parts if p]) or display
                return {
                    "place_name": place_name,
                    "address": {
                        "display_name": display,
                        "city": addr.get("city") or addr.get("town") or addr.get("village") or "",
                        "district": addr.get("state_district") or addr.get("county") or "",
                        "state": addr.get("state") or "",
                        "country": addr.get("country") or "",
                    },
                    "status": {
                        "source": "OSM Nominatim",
                        "status": "ok",
                        "items_found": 1,
                        "note": "Reverse geocoded location",
                    },
                }
        except Exception as e:
            logger.debug(f"Nominatim lookup skipped/failed: {e}")

        return {
            "place_name": f"Location ({lat:.4f}, {lng:.4f})",
            "address": {},
            "status": {
                "source": "OSM Nominatim",
                "status": "unavailable",
                "items_found": 0,
                "note": "Reverse geocoding unavailable offline or timed out",
            },
        }

    def _merge_discovered(
        self,
        primary: List[Dict[str, Any]],
        secondary: List[Dict[str, Any]],
        lat: float,
        lng: float,
    ) -> List[Dict[str, Any]]:
        merged: List[Dict[str, Any]] = []
        seen = set()
        for item in (primary + secondary):
            key = (item["name"].strip().lower(), item["water_body_type"])
            if key in seen:
                continue
            seen.add(key)
            merged.append(item)
        merged.sort(key=lambda x: x["distance_km"])
        return merged[:50]

    def _fetch_photon_water_and_borewells(
        self,
        lat: float,
        lng: float,
        radius_km: float = 25.0,
    ) -> Dict[str, Any]:
        """Discover nearby lakes, tanks, rivers, reservoirs, and borewells/wells via Photon OSM search."""
        waterbodies: List[Dict[str, Any]] = []
        borewells: List[Dict[str, Any]] = []
        seen = set()
        queries = [
            ("lake", "lake"),
            ("kere", "lake"),
            ("reservoir", "reservoir"),
            ("river", "river"),
            ("borewell", "borewell"),
        ]
        max_dist = max(radius_km, 25.0)
        any_ok = False

        excluded_keys = {"highway", "building", "shop", "tourism", "office", "landuse", "railway", "place"}
        excluded_words = ("road", "street", "apartments", "residency", "layout", "manor", "homes", "avenue", "entrance", "bridge", "stop", "station")

        def _query_photon(q_term: str, default_type: str):
            try:
                resp = requests.get(
                    "https://photon.komoot.io/api/",
                    params={"q": q_term, "lat": lat, "lon": lng, "limit": 20},
                    headers=self.HEADERS,
                    timeout=(2.0, 2.5),
                )
                if resp.status_code == 200:
                    return q_term, default_type, resp.json().get("features", [])
            except Exception as e:
                logger.debug(f"Photon query {q_term} failed: {e}")
            return q_term, default_type, None

        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda qt: _query_photon(qt[0], qt[1]), queries))

        for q_term, default_type, features in results:
            if features is None:
                continue
            any_ok = True
            for feat in features:
                props = feat.get("properties", {})
                coords = feat.get("geometry", {}).get("coordinates", [None, None])
                if coords[0] is None or coords[1] is None:
                    continue
                f_lng, f_lat = float(coords[0]), float(coords[1])
                dist = round(_haversine_km(lat, lng, f_lat, f_lng), 2)
                if dist > max_dist:
                    continue
                osm_key = str(props.get("osm_key", "")).lower()
                osm_val = str(props.get("osm_value", "")).lower()
                name = props.get("name")
                if not name:
                    continue

                name_low = name.lower()
                if osm_key in excluded_keys or any(w in name_low for w in excluded_words):
                    continue

                is_water_osm = osm_key in ("natural", "water", "waterway") or osm_val in (
                    "water", "lake", "reservoir", "pond", "river", "stream", "canal", "basin"
                )
                is_well_osm = osm_val in ("water_well", "borehole", "drinking_water") or any(
                    tok in name_low for tok in ("borewell", "bore well", "tubewell", "water well")
                )

                if not (is_water_osm or is_well_osm):
                    continue

                if is_well_osm:
                    w_type = "borewell"
                elif osm_val in ("river", "stream", "canal") or "river" in name_low:
                    w_type = "river"
                elif osm_val == "reservoir" or "reservoir" in name_low:
                    w_type = "reservoir"
                else:
                    w_type = default_type if default_type != "borewell" else "lake"

                key = (name_low, w_type)
                if key in seen:
                    continue
                seen.add(key)

                entry = {
                    "id": f"OSM_{props.get('osm_type', 'N')}_{props.get('osm_id', len(seen))}",
                    "name": name,
                    "water_body_type": w_type,
                    "latitude": f_lat,
                    "longitude": f_lng,
                    "distance_km": dist,
                    "source": "OSM Photon",
                    "district": props.get("city") or props.get("county") or "",
                    "state": props.get("state") or "",
                }
                if w_type == "borewell":
                    borewells.append(entry)
                else:
                    waterbodies.append(entry)

        waterbodies.sort(key=lambda x: x["distance_km"])
        borewells.sort(key=lambda x: x["distance_km"])
        total = len(waterbodies) + len(borewells)
        return {
            "waterbodies": waterbodies[:40],
            "borewells": borewells[:20],
            "status": {
                "source": "OSM Photon (Live)",
                "status": "ok" if (any_ok and total > 0) else ("empty" if any_ok else "unavailable"),
                "items_found": total,
                "note": f"Discovered {len(waterbodies)} lakes/rivers & {len(borewells)} borewells/wells within {max_dist:.0f} km",
            },
        }

    def _fetch_overpass_water_and_borewells(
        self,
        lat: float,
        lng: float,
        radius_km: float = 8.0,
    ) -> Dict[str, Any]:
        """Discover nearby lakes, rivers, reservoirs, and borewells via OSM Overpass."""
        radius_m = int(min(max(radius_km, 2.0), 12.0) * 1000)
        query = (
            f"[out:json][timeout:10];"
            f"("
            f'nwr["natural"="water"]["name"](around:{radius_m},{lat},{lng});'
            f'nwr["water"~"lake|reservoir|pond"]["name"](around:{radius_m},{lat},{lng});'
            f'way["waterway"~"river|canal|stream"]["name"](around:{radius_m},{lat},{lng});'
            f'node["man_made"~"water_well|borehole"](around:{radius_m},{lat},{lng});'
            f'node["pump"](around:{radius_m},{lat},{lng});'
            f");out center 60;"
        )
        waterbodies: List[Dict[str, Any]] = []
        borewells: List[Dict[str, Any]] = []
        seen_names = set()

        endpoints = [
            "https://overpass-api.de/api/interpreter",
        ]

        for endpoint in endpoints:
            try:
                resp = requests.post(
                    endpoint,
                    data={"data": query},
                    headers=self.HEADERS,
                    timeout=(2.0, 3.0),
                )
                if resp.status_code != 200:
                    continue
                elements = resp.json().get("elements", [])
                for el in elements:
                    tags = el.get("tags", {})
                    el_lat = el.get("lat") or el.get("center", {}).get("lat")
                    el_lng = el.get("lon") or el.get("center", {}).get("lon")
                    if el_lat is None or el_lng is None:
                        continue
                    dist = round(_haversine_km(lat, lng, float(el_lat), float(el_lng)), 2)

                    is_borewell = (
                        tags.get("man_made") in ("water_well", "borehole")
                        or "pump" in tags
                    )
                    if is_borewell:
                        name = tags.get("name") or f"Borewell / Water Well (OSM #{el.get('id')})"
                        borewells.append({
                            "id": f"OSM_BW_{el.get('id')}",
                            "name": name,
                            "water_body_type": "borewell",
                            "latitude": float(el_lat),
                            "longitude": float(el_lng),
                            "distance_km": dist,
                            "source": "OSM Overpass",
                            "tags": {k: tags[k] for k in ("man_made", "pump", "depth", "drinking_water") if k in tags},
                        })
                    else:
                        w_type = "river" if tags.get("waterway") else (
                            "reservoir" if tags.get("water") == "reservoir" else "lake"
                        )
                        name = tags.get("name") or f"Unnamed {w_type.title()} (OSM #{el.get('id')})"
                        key = (name.lower(), w_type)
                        if key in seen_names:
                            continue
                        seen_names.add(key)
                        waterbodies.append({
                            "id": f"OSM_WB_{el.get('id')}",
                            "name": name,
                            "water_body_type": w_type,
                            "latitude": float(el_lat),
                            "longitude": float(el_lng),
                            "distance_km": dist,
                            "source": "OSM Overpass",
                        })

                waterbodies.sort(key=lambda x: x["distance_km"])
                borewells.sort(key=lambda x: x["distance_km"])
                total = len(waterbodies) + len(borewells)
                return {
                    "waterbodies": waterbodies[:40],
                    "borewells": borewells[:30],
                    "status": {
                        "source": "OSM Overpass",
                        "status": "ok" if total > 0 else "empty",
                        "items_found": total,
                        "note": f"Found {len(waterbodies)} named water bodies & {len(borewells)} borewells/wells within {radius_km:.0f} km",
                    },
                }
            except Exception as e:
                logger.debug(f"Overpass endpoint {endpoint} failed: {e}")

        return {
            "waterbodies": [],
            "borewells": [],
            "status": {
                "source": "OSM Overpass",
                "status": "unavailable",
                "items_found": 0,
                "note": "OSM Overpass unavailable offline or timed out",
            },
        }

    def _fetch_wqp_stations_and_records(
        self,
        lat: float,
        lng: float,
        radius_km: float = 20.0,
        years: int = 5,
    ) -> Dict[str, Any]:
        """Query Water Quality Portal (USGS/EPA) for public lab monitoring stations & 5-year records."""
        stations: List[Dict[str, Any]] = []
        records: List[Dict[str, Any]] = []
        deg_lat = radius_km / 111.0
        deg_lng = radius_km / max(111.0 * math.cos(math.radians(lat)), 10.0)
        b_box = f"{lng - deg_lng:.4f},{lat - deg_lat:.4f},{lng + deg_lng:.4f},{lat + deg_lat:.4f}"

        try:
            resp = requests.get(
                "https://www.waterqualitydata.us/data/Station/search",
                params={"bBox": b_box, "mimeType": "geojson", "zip": "no"},
                headers=self.HEADERS,
                timeout=(2.0, 2.5),
            )
            if resp.status_code == 200:
                features = resp.json().get("features", [])[:15]
                for feat in features:
                    props = feat.get("properties", {})
                    coords = feat.get("geometry", {}).get("coordinates", [None, None])
                    if coords[0] is None or coords[1] is None:
                        continue
                    s_lng, s_lat = float(coords[0]), float(coords[1])
                    s_type_raw = str(props.get("MonitoringLocationTypeName", "")).lower()
                    w_type = "borewell" if ("well" in s_type_raw or "groundwater" in s_type_raw) else (
                        "river" if ("stream" in s_type_raw or "river" in s_type_raw) else "lake"
                    )
                    stations.append({
                        "id": str(props.get("MonitoringLocationIdentifier", "WQP_STN")),
                        "name": str(props.get("MonitoringLocationName", "WQP Station")),
                        "water_body_type": w_type,
                        "latitude": s_lat,
                        "longitude": s_lng,
                        "distance_km": round(_haversine_km(lat, lng, s_lat, s_lng), 2),
                        "source": "Water Quality Portal (USGS/EPA)",
                    })

                if stations:
                    start_str = (datetime.now() - timedelta(days=years * 365)).strftime("%m-%d-%Y")
                    r_resp = requests.get(
                        "https://www.waterqualitydata.us/data/Result/search",
                        params={
                            "bBox": b_box,
                            "startDateLo": start_str,
                            "mimeType": "csv",
                            "zip": "no",
                        },
                        headers=self.HEADERS,
                        timeout=(2.0, 2.5),
                    )
                    if r_resp.status_code == 200 and r_resp.text:
                        import csv
                        import io
                        reader = csv.DictReader(io.StringIO(r_resp.text))
                        for i, row in enumerate(reader):
                            if i >= 200:
                                break
                            val_str = row.get("ResultMeasureValue")
                            if not val_str:
                                continue
                            try:
                                val = float(val_str)
                            except ValueError:
                                continue
                            records.append({
                                "station_id": row.get("MonitoringLocationIdentifier", ""),
                                "parameter": row.get("CharacteristicName", "").lower(),
                                "value": val,
                                "unit": row.get("ResultMeasure/MeasureUnitCode", ""),
                                "timestamp": row.get("ActivityStartDate", ""),
                            })

                return {
                    "stations": stations,
                    "records": records,
                    "status": {
                        "source": "Water Quality Portal (USGS/EPA)",
                        "status": "ok" if stations else "empty",
                        "items_found": len(stations),
                        "note": f"Found {len(stations)} WQP stations & {len(records)} 5-yr records" if stations else "No WQP coverage in this region",
                    },
                }
        except Exception as e:
            logger.debug(f"WQP lookup skipped/failed: {e}")

        return {
            "stations": [],
            "records": [],
            "status": {
                "source": "Water Quality Portal (USGS/EPA)",
                "status": "unavailable",
                "items_found": 0,
                "note": "WQP unavailable offline or timed out",
            },
        }

    def _fetch_open_meteo_5yr(self, lat: float, lng: float, years: int = 5) -> Dict[str, Any]:
        """Fetch recent 5-year rainfall & temperature summary from Open-Meteo."""
        end_date = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=years * 365)).strftime("%Y-%m-%d")
        climate: Dict[str, Any] = {}

        try:
            resp = requests.get(
                "https://archive-api.open-meteo.com/v1/archive",
                params={
                    "latitude": lat,
                    "longitude": lng,
                    "start_date": start_date,
                    "end_date": end_date,
                    "daily": "temperature_2m_mean,precipitation_sum",
                    "timezone": "auto",
                },
                headers=self.HEADERS,
                timeout=(2.0, 3.0),
            )
            if resp.status_code == 200:
                daily = resp.json().get("daily", {})
                temps = [t for t in daily.get("temperature_2m_mean", []) if t is not None]
                rains = [r for r in daily.get("precipitation_sum", []) if r is not None]
                if temps or rains:
                    total_rain = sum(rains)
                    climate = {
                        "period_years": years,
                        "mean_temperature_c": round(sum(temps) / len(temps), 1) if temps else None,
                        "annual_rainfall_mm": round(total_rain / max(years, 1), 1) if rains else None,
                        "rainy_days_per_year": round(sum(1 for r in rains if r >= 2.5) / max(years, 1), 1) if rains else None,
                        "source": "Open-Meteo ERA5 Archive",
                    }
                    return {
                        "climate": climate,
                        "status": {
                            "source": "Open-Meteo 5-Yr Climate",
                            "status": "ok",
                            "items_found": len(temps),
                            "note": f"5-yr avg temp {climate.get('mean_temperature_c')}°C, rainfall {climate.get('annual_rainfall_mm')} mm/yr",
                        },
                    }
        except Exception as e:
            logger.debug(f"Open-Meteo lookup skipped/failed: {e}")

        return {
            "climate": {},
            "status": {
                "source": "Open-Meteo 5-Yr Climate",
                "status": "unavailable",
                "items_found": 0,
                "note": "Open-Meteo archive unavailable offline or timed out",
            },
        }
