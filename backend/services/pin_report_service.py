"""
Pin Intelligence & Complete 5-Year Waterbody/Borewell Report Service.
Combines live internet discovery (OSM Nominatim, Overpass, WQP, Open-Meteo) with the
5-year historical corpus across all lakes, rivers, and borewells.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.config import settings
from backend.geochem.speciation import GeochemService
from backend.models.bloom import BloomRiskService
from backend.models.health import HealthRiskService
from backend.models.wqi import WQIService, compute_wqi_arithmetic, get_wqi_category
from backend.quantum.binding import TreatmentService
from backend.schemas import (
    ConfidenceLevel,
    ContaminantReport,
    DataTier,
    GeochemExplanation,
    ParameterStatus,
    ParameterSummary,
    PinInternetSource,
    PinReferenceWaterBody,
    PinReportResponse,
    UsabilityResult,
    UsabilityVerdict,
    WQIResult,
    WaterBody,
    WaterBodyType,
)
from backend.services.analysis_service import AnalysisService
from backend.services.data_service import DataService
from backend.services.internet_water_service import InternetWaterService, _haversine_km

logger = logging.getLogger(__name__)


class PinReportService:
    """Builds complete 5-year reports for any map pin with cross-waterbody & borewell references."""

    def __init__(
        self,
        data_service: DataService,
        analysis_service: AnalysisService,
        health_service: HealthRiskService,
        treatment_service: TreatmentService,
        wqi_service: WQIService,
        bloom_service: BloomRiskService,
        geochem_service: GeochemService,
        internet_service: Optional[InternetWaterService] = None,
    ):
        self.data_service = data_service
        self.analysis_service = analysis_service
        self.health_service = health_service
        self.treatment_service = treatment_service
        self.wqi_service = wqi_service
        self.bloom_service = bloom_service
        self.geochem_service = geochem_service
        self.internet_service = internet_service or InternetWaterService()
        self._corpus_cache: Dict[int, Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]] = {}

    def warm_cache(self, years: int = 5) -> None:
        """Pre-compute corpus reference benchmarks so initial pin requests respond immediately."""
        if self.data_service.records_df is None or self.data_service.waterbodies_gdf is None:
            return
        cutoff = datetime.now() - timedelta(days=years * 365)
        records_5yr = self.data_service.records_df[self.data_service.records_df["timestamp"] >= cutoff]
        self._build_corpus_references(12.9716, 77.5946, records_5yr, years)

    def build_pin_report(
        self,
        lat: float,
        lng: float,
        years: int = 5,
        radius_km: float = 25.0,
        waterbody_id: Optional[str] = None,
        prefer_type: Optional[str] = None,
    ) -> PinReportResponse:
        """Build a complete 5-year intelligence report for a dropped map pin."""
        internet_data = self.internet_service.discover_at_pin(lat, lng, radius_km=min(radius_km, 10.0), years=years)
        place_name = internet_data["place_name"]
        address = internet_data["address"]

        # 1. Build 5-year reference summary for ALL corpus stations (lakes, rivers, borewells)
        cutoff = datetime.now() - timedelta(days=years * 365)
        records_5yr = self.data_service.records_df[
            self.data_service.records_df["timestamp"] >= cutoff
        ].copy()

        reference_list, corpus_stations_meta = self._build_corpus_references(lat, lng, records_5yr, years)

        # Merge internet-discovered OSM/WQP waterbodies & borewells with IDW-estimated 5-yr WQI
        internet_wbs = internet_data.get("waterbodies", [])
        internet_bws = internet_data.get("borewells", [])
        wqp_stations = internet_data.get("wqp_stations", [])

        existing_names = {r.name.strip().lower() for r in reference_list}
        for item in (wqp_stations + internet_wbs + internet_bws):
            if item["name"].strip().lower() in existing_names:
                continue
            existing_names.add(item["name"].strip().lower())
            est_wqi, est_cat, est_verdict, est_worst = self._estimate_wqi_for_point(
                float(item["latitude"]),
                float(item["longitude"]),
                item["water_body_type"],
                reference_list,
            )
            reference_list.append(
                PinReferenceWaterBody(
                    id=item["id"],
                    name=item["name"],
                    water_body_type=item["water_body_type"],
                    state=item.get("state") or address.get("state", ""),
                    district=item.get("district") or address.get("district", "") or address.get("city", ""),
                    latitude=item["latitude"],
                    longitude=item["longitude"],
                    distance_km=item["distance_km"],
                    source=item["source"],
                    tier=DataTier.ESTIMATED if "OSM" in item["source"] else DataTier.MEASURED,
                    wqi_5yr=est_wqi,
                    wqi_category=est_cat,
                    verdict_5yr=est_verdict,
                    worst_contaminants=est_worst,
                    record_count_5yr=0,
                    key_parameters={},
                )
            )

        reference_list.sort(key=lambda r: (0 if r.record_count_5yr > 0 else 1, r.distance_km))

        # 2. Identify target waterbody at pin (direct match <= 1.2km, OSM feature, or spatial IDW)
        matched_station, match_type, target_type_hint = self._match_target_at_pin(
            lat, lng, waterbody_id, prefer_type, corpus_stations_meta, internet_wbs, internet_bws
        )

        # Satellite optical summary at pinned coordinates
        sat_df = self.data_service.satellite.get_time_series_for_waterbody("PIN", lat, lng, years=years)
        sat_summary = {
            "observations": int(len(sat_df)),
            "mean_ndwi": round(float(sat_df["ndwi"].mean()), 3) if len(sat_df) else None,
            "mean_mndwi": round(float(sat_df["mndwi"].mean()), 3) if len(sat_df) else None,
            "mean_turbidity_ntu": round(float(sat_df["turbidity_ntu"].mean()), 2) if len(sat_df) else None,
            "mean_chlorophyll_ugl": round(float(sat_df["chlorophyll_ugl"].mean()), 2) if len(sat_df) else None,
            "note": "Sentinel-2 optical indices detect surface color/turbidity/chlorophyll; invisible solutes (F, As, NO3) require lab/interpolated ground data.",
        }

        if match_type == "direct_station" and matched_station is not None:
            wb_id = matched_station.id
            target_wb = matched_station
            target_df = records_5yr[records_5yr["waterbody_id"] == wb_id].copy()
            interp_sources = [f"{matched_station.name} ({matched_station.agency or 'Monitoring'}, 0-{matched_station.distance_km:.1f} km)"]
            verdict = self.data_service.get_usability_verdict(wb_id, years=years)
            contaminant_report = self.data_service.get_contaminant_report(wb_id, years=years)
            wqi_dict = self.wqi_service.compute_waterbody_wqi(wb_id, records_5yr, "arithmetic")
            wqi_res = WQIResult(waterbody_id=wb_id, **wqi_dict) if wqi_dict else None
            geochem = self.analysis_service.get_geochemical_explanation(wb_id, latest_only=True)
            health = self.health_service.assess_waterbody(wb_id, records_5yr)
            bloom = self.bloom_service.predict_bloom_risk(wb_id, records_5yr, sat_df)
        else:
            # Build spatially interpolated 5-year synthetic dataframe for the pinned site / OSM feature
            pin_id = matched_station.id if matched_station else f"PIN_{lat:.4f}_{lng:.4f}"
            pin_name = matched_station.name if matched_station else f"Pinned Site ({place_name})"
            wb_type = WaterBodyType(target_type_hint) if target_type_hint in [t.value for t in WaterBodyType] else WaterBodyType.LAKE

            target_df, interp_sources = self._interpolate_pin_records(
                pin_id=pin_id,
                lat=lat,
                lng=lng,
                target_type=wb_type.value,
                records_5yr=records_5yr,
                corpus_meta=corpus_stations_meta,
            )

            verdict, contaminant_report, wqi_res, geochem, health, bloom = self._analyze_virtual_pin(
                pin_id=pin_id,
                pin_df=target_df,
                sat_df=sat_df,
                years=years,
            )
            target_wb = WaterBody(
                id=pin_id,
                name=pin_name,
                water_body_type=wb_type,
                latitude=lat,
                longitude=lng,
                state=address.get("state", "") or "Unknown",
                district=address.get("district", "") or address.get("city", "") or "Unknown",
                basin="Interpolated Regional Basin",
                agency="AquaTwin IDW + Internet Fusion",
                is_active=True,
                parameters_available=sorted(target_df["parameter"].unique().tolist()) if not target_df.empty else [],
                data_start_year=datetime.now().year - years,
                data_end_year=datetime.now().year,
                record_count=len(target_df),
                wqi=wqi_res.wqi if wqi_res else None,
                wqi_category=wqi_res.category if wqi_res else None,
                verdict=verdict.verdict,
                distance_km=matched_station.distance_km if matched_station else 0.0,
            )

        # 3. Treatment design for worst treatable contaminant (or fluoride/nitrate fallback)
        treatable = ["fluoride", "arsenate", "arsenite", "nitrate", "lead", "cadmium"]
        worst_treatable = next((c for c in contaminant_report.worst_contaminants if c in treatable), None)
        if worst_treatable is None:
            if "arsenic" in contaminant_report.worst_contaminants:
                worst_treatable = "arsenate"
            elif "fluoride" in (target_df["parameter"].unique().tolist() if not target_df.empty else []):
                worst_treatable = "fluoride"
            else:
                worst_treatable = "nitrate"

        conc = 1.0
        unit = "mg/L"
        param_lookup = "arsenic" if worst_treatable == "arsenate" else worst_treatable
        if not target_df.empty:
            p_rows = target_df[target_df["parameter"] == param_lookup]
            if not p_rows.empty:
                conc = float(p_rows.sort_values("timestamp")["value"].iloc[-1])
                unit = str(p_rows.sort_values("timestamp")["unit"].iloc[-1])

        treatment_dict = self.treatment_service.design_treatment(
            waterbody_id=target_wb.id,
            target_contaminant=worst_treatable,
            initial_concentration=max(conc, 0.05),
            unit=unit,
        )
        from backend.schemas import TreatmentDesign
        treatment = TreatmentDesign(**treatment_dict)

        # 4. Aggregate 5-year regional benchmark stats across all waterbodies & borewells
        corpus_refs = [r for r in reference_list if r.record_count_5yr > 0 and r.wqi_5yr is not None]
        surface_refs = [r for r in corpus_refs if r.water_body_type != "borewell" and r.water_body_type != "groundwater"]
        borewell_refs = [r for r in corpus_refs if r.water_body_type in ("borewell", "groundwater")]

        reference_summary = {
            "total_corpus_stations": len(corpus_refs),
            "surface_waterbodies_count": len(surface_refs),
            "borewells_count": len(borewell_refs),
            "internet_waterbodies_count": len(internet_wbs) + len([s for s in wqp_stations if s["water_body_type"] != "borewell"]),
            "internet_borewells_count": len(internet_bws) + len([s for s in wqp_stations if s["water_body_type"] == "borewell"]),
            "mean_wqi_all_5yr": round(float(np.mean([r.wqi_5yr for r in corpus_refs])), 1) if corpus_refs else None,
            "mean_wqi_surface_5yr": round(float(np.mean([r.wqi_5yr for r in surface_refs])), 1) if surface_refs else None,
            "mean_wqi_borewells_5yr": round(float(np.mean([r.wqi_5yr for r in borewell_refs])), 1) if borewell_refs else None,
            "best_reference": corpus_refs[0].name if corpus_refs else None,
        }

        return PinReportResponse(
            lat=lat,
            lng=lng,
            place_name=place_name,
            address=address,
            years=years,
            generated_at=datetime.now(),
            target_waterbody=target_wb,
            match_type=match_type,
            interpolation_sources=interp_sources,
            verdict=verdict,
            wqi=wqi_res,
            contaminant_report=contaminant_report,
            geochem=geochem,
            health=health,
            treatment=treatment,
            bloom=bloom,
            climate_5yr=internet_data.get("climate_5yr", {}),
            satellite_summary=sat_summary,
            internet_waterbodies=internet_wbs + wqp_stations,
            internet_borewells=internet_bws,
            internet_sources_status=[PinInternetSource(**s) for s in internet_data.get("sources_status", [])],
            reference_waterbodies=reference_list,
            reference_summary=reference_summary,
        )

    def _estimate_wqi_for_point(
        self,
        lat: float,
        lng: float,
        wb_type: str,
        corpus_refs: List[PinReferenceWaterBody],
    ) -> Tuple[Optional[float], Optional[str], Optional[str], List[str]]:
        """Estimate 5-year WQI and verdict via IDW from nearest monitored corpus stations."""
        monitored = [r for r in corpus_refs if r.record_count_5yr > 0 and r.wqi_5yr is not None]
        if not monitored:
            return None, None, None, []
        if wb_type in ("borewell", "groundwater"):
            domain = [r for r in monitored if r.water_body_type in ("borewell", "groundwater")]
        else:
            domain = [r for r in monitored if r.water_body_type not in ("borewell", "groundwater")]
        pool = domain or monitored
        with_dist = sorted(
            [(r, _haversine_km(lat, lng, r.latitude, r.longitude)) for r in pool],
            key=lambda x: x[1],
        )[:3]
        weights = [1.0 / max(d, 0.3) ** 1.5 for _, d in with_dist]
        w_sum = sum(weights)
        est_wqi = round(sum(r.wqi_5yr * w for (r, _), w in zip(with_dist, weights)) / w_sum, 1)
        est_cat = get_wqi_category(est_wqi)
        if est_wqi <= 25:
            est_verdict = "drinking"
        elif est_wqi <= 50:
            est_verdict = "bathing"
        elif est_wqi <= 75:
            est_verdict = "irrigation"
        elif est_wqi <= 95:
            est_verdict = "fishing"
        else:
            est_verdict = "not_usable"
        est_worst = with_dist[0][0].worst_contaminants[:3]
        return est_wqi, est_cat, est_verdict, est_worst

    def get_wqi_directory(
        self,
        lat: float = 12.9716,
        lng: float = 77.5946,
        years: int = 5,
        search: Optional[str] = None,
        water_body_type: Optional[str] = None,
        include_internet: bool = True,
    ) -> Dict[str, Any]:
        """Return full India-wide + Bengaluru + live internet WQI directory."""
        cutoff = datetime.now() - timedelta(days=years * 365)
        records_5yr = self.data_service.records_df[
            self.data_service.records_df["timestamp"] >= cutoff
        ].copy()
        refs, _ = self._build_corpus_references(lat, lng, records_5yr, years)

        internet_status = []
        if include_internet:
            inet = self.internet_service.discover_at_pin(lat, lng, radius_km=25.0, years=years)
            internet_status = inet.get("sources_status", [])
            existing = {r.name.strip().lower() for r in refs}
            for item in (inet.get("wqp_stations", []) + inet.get("waterbodies", []) + inet.get("borewells", [])):
                if item["name"].strip().lower() in existing:
                    continue
                existing.add(item["name"].strip().lower())
                est_wqi, est_cat, est_verdict, est_worst = self._estimate_wqi_for_point(
                    float(item["latitude"]), float(item["longitude"]), item["water_body_type"], refs
                )
                refs.append(
                    PinReferenceWaterBody(
                        id=item["id"],
                        name=item["name"],
                        water_body_type=item["water_body_type"],
                        state=item.get("state") or "",
                        district=item.get("district") or "",
                        latitude=item["latitude"],
                        longitude=item["longitude"],
                        distance_km=round(_haversine_km(lat, lng, float(item["latitude"]), float(item["longitude"])), 2),
                        source=item["source"],
                        tier=DataTier.ESTIMATED,
                        wqi_5yr=est_wqi,
                        wqi_category=est_cat,
                        verdict_5yr=est_verdict,
                        worst_contaminants=est_worst,
                        record_count_5yr=0,
                        key_parameters={},
                    )
                )

        if search:
            q = search.strip().lower()
            refs = [
                r for r in refs
                if q in r.name.lower() or q in r.state.lower() or q in r.district.lower() or q in r.source.lower()
            ]
        if water_body_type and water_body_type != "all":
            if water_body_type == "surface":
                refs = [r for r in refs if r.water_body_type not in ("borewell", "groundwater")]
            elif water_body_type == "borewell":
                refs = [r for r in refs if r.water_body_type in ("borewell", "groundwater")]
            else:
                refs = [r for r in refs if r.water_body_type == water_body_type]

        refs.sort(key=lambda r: (r.distance_km, r.wqi_5yr or 999))
        return {
            "total": len(refs),
            "years": years,
            "center": {"lat": lat, "lng": lng},
            "waterbodies": [r.model_dump() for r in refs],
            "internet_sources_status": internet_status,
        }

    def _build_corpus_references(
        self,
        lat: float,
        lng: float,
        records_5yr: pd.DataFrame,
        years: int,
    ) -> Tuple[List[PinReferenceWaterBody], List[Dict[str, Any]]]:
        if self.data_service.waterbodies_gdf is None:
            return [], []

        if years not in self._corpus_cache:
            standards = settings.standards.drinking.model_dump()
            cached_refs = []
            cached_meta = []
            grouped_wb = (
                {wid: g for wid, g in records_5yr.groupby("waterbody_id", sort=False)}
                if records_5yr is not None and not records_5yr.empty
                else {}
            )
            empty_wb = records_5yr.iloc[0:0] if records_5yr is not None else pd.DataFrame()
            for _, row in self.data_service.waterbodies_gdf.iterrows():
                wb_id = row["id"]
                wb_df = grouped_wb.get(wb_id, empty_wb)
                wb_type = str(row["water_body_type"])

                wqi_val = None
                wqi_cat = None
                verdict_str = None
                worst: List[str] = []
                key_means: Dict[str, float] = {}

                if not wb_df.empty:
                    means = {str(k): float(v) for k, v in wb_df.groupby("parameter")["value"].mean().items()}
                    wqi_raw, _ = compute_wqi_arithmetic(means, standards)
                    wqi_val = round(float(wqi_raw), 1)
                    wqi_cat = get_wqi_category(wqi_val)

                    def _exceeds_cat(cat_std: Dict[str, Dict[str, Any]]) -> bool:
                        for p_name, lim in cat_std.items():
                            if p_name not in means:
                                continue
                            val = means[p_name]
                            if lim.get("max") is not None and val > lim["max"]:
                                return True
                            if lim.get("min") is not None and val < lim["min"]:
                                return True
                        return False

                    if not _exceeds_cat(standards):
                        verdict_str = UsabilityVerdict.DRINKING.value
                    elif not _exceeds_cat(settings.standards.bathing.model_dump()):
                        verdict_str = UsabilityVerdict.BATHING.value
                    elif not _exceeds_cat(settings.standards.irrigation.model_dump()):
                        verdict_str = UsabilityVerdict.IRRIGATION.value
                    elif not _exceeds_cat(settings.standards.fishing.model_dump()):
                        verdict_str = UsabilityVerdict.FISHING.value
                    else:
                        verdict_str = UsabilityVerdict.NOT_USABLE.value

                    exceed_ratios = []
                    for p_name, val in means.items():
                        std = standards.get(p_name)
                        if not std:
                            continue
                        if std.get("max") is not None and val > std["max"]:
                            denom = max(float(std["max"]), 1e-6)
                            exceed_ratios.append((val / denom, p_name))
                        elif std.get("min") is not None and std["min"] > 0 and val < std["min"]:
                            exceed_ratios.append((std["min"] / max(val, 1e-6), p_name))
                    exceed_ratios.sort(reverse=True)
                    worst = [p_name for _, p_name in exceed_ratios[:5]]

                    for p in ["ph", "tds", "fluoride", "arsenic", "nitrate", "bod", "dissolved_oxygen", "total_coliform"]:
                        if p in means:
                            key_means[p] = round(float(means[p]), 3)

                cached_refs.append({
                    "id": wb_id,
                    "name": str(row["name"]),
                    "water_body_type": wb_type,
                    "state": str(row.get("state", "")),
                    "district": str(row.get("district", "")),
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                    "source": str(row.get("agency", "CPCB/CGWB")),
                    "tier": DataTier.MEASURED,
                    "wqi_5yr": wqi_val,
                    "wqi_category": wqi_cat,
                    "verdict_5yr": verdict_str,
                    "worst_contaminants": worst,
                    "record_count_5yr": int(len(wb_df)),
                    "key_parameters": key_means,
                })
                cached_meta.append({
                    "id": wb_id,
                    "name": str(row["name"]),
                    "water_body_type": wb_type,
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                    "agency": str(row.get("agency", "")),
                })
            self._corpus_cache[years] = (cached_refs, cached_meta)

        cached_refs, cached_meta = self._corpus_cache[years]
        refs = [
            PinReferenceWaterBody(
                **r,
                distance_km=round(_haversine_km(lat, lng, r["latitude"], r["longitude"]), 2),
            )
            for r in cached_refs
        ]
        meta_list = [
            {
                **m,
                "distance_km": round(_haversine_km(lat, lng, m["latitude"], m["longitude"]), 2),
            }
            for m in cached_meta
        ]
        return refs, meta_list

    def _match_target_at_pin(
        self,
        lat: float,
        lng: float,
        waterbody_id: Optional[str],
        prefer_type: Optional[str],
        corpus_meta: List[Dict[str, Any]],
        internet_wbs: List[Dict[str, Any]],
        internet_bws: List[Dict[str, Any]],
    ) -> Tuple[Optional[WaterBody], str, str]:
        if waterbody_id:
            wb = self.data_service.get_waterbody(waterbody_id)
            if wb:
                wb.distance_km = round(_haversine_km(lat, lng, wb.latitude, wb.longitude), 2)
                return wb, "direct_station", wb.water_body_type.value

        # Check closest corpus station within 1.5 km
        if corpus_meta:
            closest_corpus = min(corpus_meta, key=lambda x: x["distance_km"])
            if closest_corpus["distance_km"] <= 1.5:
                wb = self.data_service.get_waterbody(closest_corpus["id"])
                if wb:
                    wb.distance_km = closest_corpus["distance_km"]
                    return wb, "direct_station", wb.water_body_type.value

        # Check closest OSM-discovered waterbody or borewell within 1.5 km
        osm_candidates = (internet_wbs or []) + (internet_bws or [])
        if prefer_type == "borewell" and internet_bws:
            osm_candidates = internet_bws
        if osm_candidates:
            closest_osm = min(osm_candidates, key=lambda x: x["distance_km"])
            if closest_osm["distance_km"] <= 1.5:
                wb = WaterBody(
                    id=closest_osm["id"],
                    name=closest_osm["name"],
                    water_body_type=WaterBodyType(closest_osm["water_body_type"])
                    if closest_osm["water_body_type"] in [t.value for t in WaterBodyType]
                    else WaterBodyType.LAKE,
                    latitude=closest_osm["latitude"],
                    longitude=closest_osm["longitude"],
                    state="",
                    district="",
                    agency="OSM Overpass",
                    distance_km=closest_osm["distance_km"],
                )
                return wb, "osm_discovered_interpolated", closest_osm["water_body_type"]

        # Fallback: infer type from nearest borewell vs surface feature or prefer_type
        inferred_type = prefer_type or "lake"
        return None, "spatial_interpolated", inferred_type

    def _interpolate_pin_records(
        self,
        pin_id: str,
        lat: float,
        lng: float,
        target_type: str,
        records_5yr: pd.DataFrame,
        corpus_meta: List[Dict[str, Any]],
    ) -> Tuple[pd.DataFrame, List[str]]:
        """Generate IDW spatially interpolated 5-year records from nearest monitored stations."""
        if not corpus_meta or records_5yr.empty:
            return pd.DataFrame(), []

        # Prefer stations of matching domain (borewell vs surface) if available
        if target_type in ("borewell", "groundwater"):
            same_domain = [m for m in corpus_meta if m["water_body_type"] in ("borewell", "groundwater")]
        else:
            same_domain = [m for m in corpus_meta if m["water_body_type"] not in ("borewell", "groundwater")]

        candidates = sorted(same_domain or corpus_meta, key=lambda x: x["distance_km"])[:4]
        weights = [1.0 / max(c["distance_km"], 0.25) ** 1.5 for c in candidates]
        w_sum = sum(weights)
        norm_weights = {c["id"]: w / w_sum for c, w in zip(candidates, weights)}
        sources_desc = [
            f"{c['name']} ({c['water_body_type']}, {c['distance_km']:.1f} km, wt {norm_weights[c['id']]*100:.0f}%)"
            for c in candidates
        ]

        sub = records_5yr[records_5yr["waterbody_id"].isin(norm_weights.keys())].copy()
        if sub.empty:
            return pd.DataFrame(), sources_desc

        sub["month"] = sub["timestamp"].dt.to_period("M").dt.to_timestamp()
        monthly = sub.groupby(["waterbody_id", "parameter", "unit", "month"])["value"].mean().reset_index()

        rows = []
        for (param, unit), p_group in monthly.groupby(["parameter", "unit"]):
            for month, m_group in p_group.groupby("month"):
                val_num = 0.0
                val_den = 0.0
                for _, r in m_group.iterrows():
                    w = norm_weights.get(r["waterbody_id"], 0.0)
                    val_num += w * float(r["value"])
                    val_den += w
                if val_den > 0:
                    rows.append({
                        "waterbody_id": pin_id,
                        "parameter": param,
                        "value": round(val_num / val_den, 3),
                        "unit": unit,
                        "timestamp": month,
                        "tier": DataTier.INTERPOLATED.value,
                        "confidence": round(max(0.35, 0.85 - min(candidates[0]["distance_km"], 500) / 1000), 2),
                        "source": "IDW Spatial Interpolation",
                        "station_id": pin_id,
                    })

        df = pd.DataFrame(rows)
        if not df.empty:
            df["timestamp"] = pd.to_datetime(df["timestamp"])
        return df, sources_desc

    def _analyze_virtual_pin(
        self,
        pin_id: str,
        pin_df: pd.DataFrame,
        sat_df: pd.DataFrame,
        years: int,
    ) -> Tuple[UsabilityResult, ContaminantReport, Optional[WQIResult], GeochemExplanation, Any, Any]:
        """Run full 5-year evaluation directly on an interpolated dataframe."""
        if pin_df.empty:
            empty_verdict = UsabilityResult(
                verdict=UsabilityVerdict.NOT_USABLE,
                confidence=ConfidenceLevel.INSUFFICIENT,
                reasons=["Insufficient monitoring data near pin"],
                parameters_checked=0,
                parameters_exceeding=0,
                details={},
                plain_language="Insufficient monitoring data to determine usability",
            )
            empty_contam = ContaminantReport(
                waterbody_id=pin_id, period_years=years, parameters=[], worst_contaminants=[], seasonal_summary={}, trend_summary={}
            )
            geochem = self.geochem_service.analyze_waterbody(pin_id, pin_df)
            if "error" in geochem:
                geochem = GeochemExplanation(
                    waterbody_id=pin_id, timestamp=datetime.now(), speciation=[], saturation_indices=[],
                    ph_effect="No data", redox_effect="No data", key_findings=[], confidence=ConfidenceLevel.INSUFFICIENT, tier=DataTier.INTERPOLATED
                )
            else:
                geochem = GeochemExplanation(**geochem)
            health = self.health_service.assess_waterbody(pin_id, pin_df)
            bloom = self.bloom_service.predict_bloom_risk(pin_id, pin_df, sat_df)
            return empty_verdict, empty_contam, None, geochem, health, bloom

        # Parameter summaries
        details: Dict[str, ParameterSummary] = {}
        exceeding_list: List[ParameterSummary] = []
        worst: List[str] = []
        reasons: List[str] = []
        seasonal_summary: Dict[str, Dict[str, float]] = {}
        trend_summary: Dict[str, str] = {}

        for param, group in pin_df.groupby("parameter"):
            vals = group["value"].tolist()
            limit, limit_type = self.data_service._get_standard_limit(param)
            exc_count = 0
            if limit is not None:
                exc_count = sum(1 for v in vals if (v > limit if limit_type == "max" else v < limit))
            mean_val = float(np.mean(vals))
            status = ParameterStatus.WITHIN_LIMIT
            if limit is not None:
                if (limit_type == "max" and mean_val > limit) or (limit_type == "min" and mean_val < limit):
                    status = ParameterStatus.EXCEEDS_LIMIT

            group_s = group.copy()
            group_s["season"] = group_s["timestamp"].dt.month.apply(self.data_service._get_season)
            seasonal = group_s.groupby("season")["value"].mean().to_dict()
            trend, trend_p = self.data_service._compute_trend(vals)
            if seasonal:
                seasonal_summary[param] = seasonal
            if trend:
                trend_summary[param] = trend

            summary = ParameterSummary(
                parameter=param,
                unit=str(group["unit"].iloc[0]),
                mean=mean_val,
                median=float(np.median(vals)),
                min=float(np.min(vals)),
                max=float(np.max(vals)),
                std=float(np.std(vals)),
                count=len(vals),
                exceedance_count=exc_count,
                exceedance_rate=exc_count / len(vals),
                limit=limit,
                limit_type=limit_type,
                status=status,
                confidence=float(group["confidence"].mean()),
                tier=DataTier.INTERPOLATED,
                seasonal_pattern=seasonal,
                trend=trend,
                trend_p_value=trend_p,
            )
            details[param] = summary
            if status == ParameterStatus.EXCEEDS_LIMIT:
                exceeding_list.append(summary)
                worst.append(param)
                limit_str = f">{limit}" if limit_type == "max" else f"<{limit}"
                reasons.append(f"{param}: {mean_val:.2f} {summary.unit} (limit {limit_str} {summary.unit})")

        def check_cat(cat_std: Dict[str, Dict]) -> bool:
            for p, lim in cat_std.items():
                if p not in details:
                    continue
                v = details[p].mean
                if lim.get("max") is not None and v > lim["max"]:
                    return True
                if lim.get("min") is not None and v < lim["min"]:
                    return True
            return False

        if not check_cat(settings.standards.drinking.model_dump()):
            v_enum, plain = UsabilityVerdict.DRINKING, "Estimated safe for drinking after conventional treatment (interpolated)"
        elif not check_cat(settings.standards.bathing.model_dump()):
            v_enum, plain = UsabilityVerdict.BATHING, "Estimated safe for bathing; not safe for drinking"
        elif not check_cat(settings.standards.irrigation.model_dump()):
            v_enum, plain = UsabilityVerdict.IRRIGATION, "Estimated safe for irrigation; not safe for drinking or bathing"
        elif not check_cat(settings.standards.fishing.model_dump()):
            v_enum, plain = UsabilityVerdict.FISHING, "Estimated suitable for aquatic life/fishing only"
        else:
            v_enum, plain = UsabilityVerdict.NOT_USABLE, "Estimated not usable without treatment"

        verdict = UsabilityResult(
            verdict=v_enum,
            confidence=ConfidenceLevel.MEDIUM,
            reasons=reasons,
            parameters_checked=len(details),
            parameters_exceeding=len(exceeding_list),
            details=details,
            plain_language=plain,
        )
        contam_report = ContaminantReport(
            waterbody_id=pin_id,
            period_years=years,
            parameters=exceeding_list,
            worst_contaminants=worst,
            seasonal_summary=seasonal_summary,
            trend_summary=trend_summary,
        )
        wqi_dict = self.wqi_service.compute_waterbody_wqi(pin_id, pin_df, "arithmetic")
        if wqi_dict:
            wqi_dict["tier"] = DataTier.INTERPOLATED
        wqi_res = WQIResult(waterbody_id=pin_id, **wqi_dict) if wqi_dict else None

        geochem_raw = self.geochem_service.analyze_waterbody(pin_id, pin_df, latest_only=True)
        geochem = GeochemExplanation(**geochem_raw) if "error" not in geochem_raw else GeochemExplanation(
            waterbody_id=pin_id, timestamp=datetime.now(), speciation=[], saturation_indices=[],
            ph_effect="Unavailable", redox_effect="Unavailable", key_findings=[], confidence=ConfidenceLevel.LOW, tier=DataTier.INTERPOLATED
        )
        health = self.health_service.assess_waterbody(pin_id, pin_df)
        health.tier = DataTier.INTERPOLATED
        bloom = self.bloom_service.predict_bloom_risk(pin_id, pin_df, sat_df)
        return verdict, contam_report, wqi_res, geochem, health, bloom

    def render_pin_html(self, report: PinReportResponse) -> str:
        """Render a complete standalone HTML report for a pinned location and all 5-year references."""
        wb = report.target_waterbody
        ref_rows = "".join(
            f"<tr>"
            f"<td>{r.name}</td>"
            f"<td>{r.water_body_type}</td>"
            f"<td>{r.distance_km:.1f} km</td>"
            f"<td>{r.source}</td>"
            f"<td>{r.wqi_5yr if r.wqi_5yr is not None else 'N/A'} ({r.wqi_category or '-'})</td>"
            f"<td>{r.verdict_5yr or 'Unmonitored (OSM)'}</td>"
            f"<td>{', '.join(r.worst_contaminants) or '-'}</td>"
            f"</tr>"
            for r in report.reference_waterbodies
        )
        all_details = sorted(
            report.verdict.details.values(),
            key=lambda p: (0 if p.status == ParameterStatus.EXCEEDS_LIMIT else 1, -p.exceedance_rate, p.parameter),
        )
        all_param_rows = "".join(
            f"<tr><td><strong>{p.parameter}</strong></td><td>{p.mean:.3f} {p.unit}</td>"
            f"<td>{p.min:.3f} &ndash; {p.max:.3f}</td>"
            f"<td>{p.limit if p.limit is not None else 'N/A'} {p.unit if p.limit is not None else ''}</td>"
            f"<td>{(p.exceedance_rate*100):.1f}%</td><td>{p.trend or 'stable'}</td>"
            f"<td><strong>{'EXCEEDS LIMIT' if p.status == ParameterStatus.EXCEEDS_LIMIT else 'WITHIN LIMIT'}</strong></td></tr>"
            for p in all_details
        )
        t = report.treatment
        treatment_html = (
            f"<p><strong>Target:</strong> {t.target_contaminant} ({t.initial_concentration:.3f} → {t.target_concentration:.3f} mg/L)<br>"
            f"<strong>Recommended Adsorbent:</strong> {t.recommended} | <strong>Dose:</strong> {t.dose_mg_per_L} mg/L | "
            f"<strong>Cost:</strong> INR {t.cost_per_1000L:.2f} / 1000L</p>"
            if t else "<p>No treatment needed.</p>"
        )
        return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>AquaTwin 5-Year Pin Report - {wb.name}</title>
<style>
body {{ font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #222; line-height: 1.5; }}
h1, h2 {{ color: #2c5f8a; }} table {{ width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 13px; }}
th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }} th {{ background: #f3f6f9; }}
.box {{ background: #f8fafc; border-left: 4px solid #2c5f8a; padding: 12px; margin: 12px 0; }}
</style></head><body>
<h1>AquaTwin v2 — Complete {report.years}-Year Pin Report</h1>
<div class="box">
  <strong>Pinned Location:</strong> {report.place_name} ({report.lat:.5f}, {report.lng:.5f})<br>
  <strong>Target Water Body / Borewell:</strong> {wb.name} ({wb.water_body_type.value}) — Match: {report.match_type}<br>
  <strong>{report.years}-Year Usability Verdict:</strong> {report.verdict.verdict.value.upper()} ({report.verdict.confidence.value} confidence) — {report.verdict.parameters_checked} parameters checked, {report.verdict.parameters_exceeding} exceeding<br>
  <strong>WQI ({report.years}-Yr):</strong> {report.wqi.wqi if report.wqi else 'N/A'} ({report.wqi.category if report.wqi else 'N/A'})<br>
  <strong>Summary:</strong> {report.verdict.plain_language}<br>
  <strong>Reference Sources:</strong> {', '.join(report.interpolation_sources) or 'Regional corpus'}
</div>
<h2>1. {report.years}-Year All Water Quality Parameters Checked ({len(all_details)})</h2>
<table><thead><tr><th>Parameter</th><th>Mean</th><th>Min - Max</th><th>Drinking Limit</th><th>Exceedance</th><th>Trend</th><th>Status</th></tr></thead>
<tbody>{all_param_rows or '<tr><td colspan="7">No parameter measurements available.</td></tr>'}</tbody></table>
<h2>2. USEPA Health Risk & Treatment Design</h2>
<p><strong>Adult Risk:</strong> {report.health.overall_risk_adult.upper()} (HI={report.health.cumulative_hq_adult:.3f}) |
<strong>Child Risk:</strong> {report.health.overall_risk_child.upper()} (HI={report.health.cumulative_hq_child:.3f})</p>
{treatment_html}
<h2>3. Recent {report.years}-Year Reference Comparison (All Water Bodies, Borewells & Internet Sources)</h2>
<p>Corpus stations: {report.reference_summary.get('total_corpus_stations', 0)} (Surface: {report.reference_summary.get('surface_waterbodies_count', 0)}, Borewells: {report.reference_summary.get('borewells_count', 0)}) |
Internet OSM/WQP discovered: {report.reference_summary.get('internet_waterbodies_count', 0)} waterbodies, {report.reference_summary.get('internet_borewells_count', 0)} borewells</p>
<table><thead><tr><th>Name</th><th>Type</th><th>Distance</th><th>Source</th><th>5-Yr WQI</th><th>5-Yr Verdict</th><th>Worst Contaminants</th></tr></thead>
<tbody>{ref_rows}</tbody></table>
</body></html>"""

    def render_pin_pdf(self, report: PinReportResponse, output_path: Path) -> Path:
        """Render the complete 5-year pin report to PDF (WeasyPrint or Matplotlib fallback)."""
        html = self.render_pin_html(report)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            import weasyprint
            weasyprint.HTML(string=html).write_pdf(str(output_path))
            return output_path
        except Exception:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            from matplotlib.backends.backend_pdf import PdfPages

            wb = report.target_waterbody
            with PdfPages(str(output_path)) as pdf:
                # Page 1: Pin target summary
                fig1 = plt.figure(figsize=(8.27, 11.69))
                lines = [
                    f"AquaTwin v2 - Complete {report.years}-Year Pin Report",
                    f"Location: {report.place_name} ({report.lat:.4f}, {report.lng:.4f})",
                    f"Target: {wb.name} [{wb.water_body_type.value}] ({report.match_type})",
                    f"Verdict: {report.verdict.verdict.value.upper()} | WQI: {report.wqi.wqi if report.wqi else 'N/A'} ({report.wqi.category if report.wqi else 'N/A'})",
                    f"Summary: {report.verdict.plain_language}",
                    "",
                    "Reference / Interpolation Sources:",
                ]
                for s in report.interpolation_sources[:6]:
                    lines.append(f"  - {s}")
                lines.append("")
                lines.append(f"{report.years}-Year Contaminant Exceedances:")
                for p in report.contaminant_report.parameters[:12]:
                    lines.append(f"  - {p.parameter}: mean={p.mean:.3f} {p.unit} (limit={p.limit}), exceed={p.exceedance_rate*100:.0f}%, trend={p.trend}")
                lines.append("")
                lines.append(f"Health Risk (USEPA): Adult={report.health.overall_risk_adult.upper()} (HI={report.health.cumulative_hq_adult:.3f}), Child={report.health.overall_risk_child.upper()} (HI={report.health.cumulative_hq_child:.3f})")
                if report.treatment:
                    t = report.treatment
                    lines.append(f"Treatment ({t.target_contaminant}): {t.recommended} | Dose={t.dose_mg_per_L} mg/L | Cost=INR {t.cost_per_1000L:.2f}/1000L")
                if report.climate_5yr:
                    lines.append(f"5-Yr Climate (Open-Meteo): Temp={report.climate_5yr.get('mean_temperature_c')} C, Rain={report.climate_5yr.get('annual_rainfall_mm')} mm/yr")
                fig1.text(0.06, 0.95, "\n".join(lines), va="top", ha="left", fontsize=8.5, family="monospace")
                pdf.savefig(fig1)
                plt.close(fig1)

                # Page 2: All Waterbodies & Borewells 5-Year Reference Table
                fig2 = plt.figure(figsize=(8.27, 11.69))
                ref_lines = [f"5-Year Reference Comparison (Lakes, Rivers, Borewells & Internet Sources)", ""]
                for r in report.reference_waterbodies[:38]:
                    wqi_s = f"{r.wqi_5yr}" if r.wqi_5yr is not None else "N/A"
                    ref_lines.append(f"- {r.name[:28]:28s} | {r.water_body_type:8s} | {r.distance_km:6.1f}km | WQI={wqi_s:5s} | {r.source[:14]}")
                fig2.text(0.06, 0.95, "\n".join(ref_lines), va="top", ha="left", fontsize=8, family="monospace")
                pdf.savefig(fig2)
                plt.close(fig2)
            return output_path
