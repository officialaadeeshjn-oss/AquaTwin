"""
Geochemical speciation and equilibrium calculations for AquaTwin v2.
Uses PyEQL for speciation calculations (pure Python alternative to PHREEQC).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any

import numpy as np

from backend.config import settings
from backend.schemas import DataTier

logger = logging.getLogger(__name__)

# Try to import PyEQL
try:
    import pyeql
    PYEQL_AVAILABLE = True
except ImportError:
    PYEQL_AVAILABLE = False
    logger.warning("PyEQL not available, using simplified speciation")


class SpeciationCalculator:
    """Calculate aqueous speciation and saturation indices."""
    
    def __init__(self):
        self.database = settings.geochem.database
        self.target_elements = settings.geochem.target_elements
        self.default_temp = settings.geochem.default_temperature
        self.default_ph = settings.geochem.default_ph
        self.default_pe = settings.geochem.default_pe
        
        if PYEQL_AVAILABLE:
            self._init_pyeql()
    
    def _init_pyeql(self):
        """Initialize PyEQL with database."""
        try:
            self.solution = pyeql.Solution()
        except Exception as e:
            logger.warning(f"PyEQL initialization failed: {e}")
    
    def compute_speciation(
        self,
        concentrations: Dict[str, float],  # parameter -> mg/L
        ph: Optional[float] = None,
        pe: Optional[float] = None,
        temperature: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Compute aqueous speciation for given water composition.
        
        Args:
            concentrations: Dict of parameter -> concentration in mg/L
            ph: pH (if None, use default)
            pe: Redox potential (if None, use default)
            temperature: Temperature in °C (if None, use default)
            
        Returns:
            Dict with speciation results
        """
        ph = ph or self.default_ph
        pe = pe or self.default_pe
        temperature = temperature or self.default_temp
        
        if PYEQL_AVAILABLE:
            return self._compute_pyeql(concentrations, ph, pe, temperature)
        else:
            return self._compute_simplified(concentrations, ph, pe, temperature)
    
    def _compute_pyeql(
        self,
        concentrations: Dict[str, float],
        ph: float,
        pe: float,
        temperature: float,
    ) -> Dict[str, Any]:
        """Compute speciation using PyEQL."""
        try:
            sol = pyeql.Solution()
            
            # Add components (PyEQL expects mol/L)
            for param, conc_mgL in concentrations.items():
                if conc_mgL <= 0:
                    continue
                molarity = self._mgL_to_molar(param, conc_mgL)
                if molarity > 0:
                    sol.add_solute(param, molarity)
            
            # Set conditions
            sol.pH = ph
            sol.temperature = temperature + 273.15  # K
            # pe not directly supported in PyEQL, would need redox couples
            
            # Calculate speciation
            speciation = sol.get_species()
            
            # Format results
            results = {}
            for element in self.target_elements:
                element_species = {k: v for k, v in speciation.items() if k.startswith(element)}
                if element_species:
                    total = sum(element_species.values())
                    if total > 0:
                        fractions = {k: v/total for k, v in element_species.items()}
                        dominant = max(fractions, key=fractions.get)
                        results[element] = {
                            "total_molality": total,
                            "species": fractions,
                            "dominant_species": dominant,
                        }
            
            # Saturation indices
            sat_indices = sol.get_saturation_indices()
            
            return {
                "speciation": results,
                "saturation_indices": sat_indices,
                "ph": ph,
                "pe": pe,
                "temperature": temperature,
                "method": "PyEQL",
            }
            
        except Exception as e:
            logger.warning(f"PyEQL computation failed: {e}, falling back to simplified")
            return self._compute_simplified(concentrations, ph, pe, temperature)
    
    def _compute_simplified(
        self,
        concentrations: Dict[str, float],
        ph: float,
        pe: float,
        temperature: float,
    ) -> Dict[str, Any]:
        """
        Simplified speciation calculations using analytical approximations.
        For key contaminants: F, As, Fe, Mn, hardness.
        """
        results = {}
        
        # Fluoride speciation: HF <-> H+ + F- (pKa = 3.17)
        if "fluoride" in concentrations:
            f_total = self._mgL_to_molar("fluoride", concentrations["fluoride"])
            if f_total > 0:
                ka_hf = 10**(-3.17)
                h = 10**(-ph)
                f_fraction = ka_hf / (ka_hf + h)
                hf_fraction = h / (ka_hf + h)
                results["F"] = {
                    "total_molality": f_total,
                    "species": {"F-": f_fraction, "HF": hf_fraction},
                    "dominant_species": "F-" if f_fraction > hf_fraction else "HF",
                }
        
        # Arsenic speciation: depends on pH and pe
        if "arsenic" in concentrations:
            as_total = self._mgL_to_molar("arsenic", concentrations["arsenic"])
            if as_total > 0:
                # Simplified: assume As(V) dominant in oxic, As(III) in anoxic
                pe_threshold = 13.2 - 0.5 * ph
                
                if pe > pe_threshold:
                    # Oxic: As(V) dominant
                    h = 10**(-ph)
                    ka1, ka2, ka3 = 10**(-2.2), 10**(-6.9), 10**(-11.5)
                    d = h**3 + ka1*h**2 + ka1*ka2*h + ka1*ka2*ka3
                    h3aso4 = h**3 / d
                    h2aso4 = ka1*h**2 / d
                    haso4 = ka1*ka2*h / d
                    aso4 = ka1*ka2*ka3 / d
                    species = {
                        "H3AsO4": h3aso4, "H2AsO4-": h2aso4,
                        "HAsO4^2-": haso4, "AsO4^3-": aso4,
                    }
                    dominant = max(species, key=species.get)
                else:
                    # Anoxic: As(III) dominant
                    h = 10**(-ph)
                    ka = 10**(-9.2)
                    h3aso3 = h / (h + ka)
                    h2aso3 = ka / (h + ka)
                    species = {"H3AsO3": h3aso3, "H2AsO3-": h2aso3}
                    dominant = max(species, key=species.get)
                
                results["As"] = {
                    "total_molality": as_total,
                    "species": species,
                    "dominant_species": dominant,
                }
        
        # Iron speciation
        if "iron" in concentrations:
            fe_total = self._mgL_to_molar("iron", concentrations["iron"])
            if fe_total > 0:
                pe_threshold_fe = 13.2 - ph
                if pe > pe_threshold_fe:
                    species = {"Fe(OH)3(aq)": 0.6, "Fe(OH)2+": 0.3, "Fe(OH)4-": 0.1}
                    dominant = "Fe(OH)3(aq)"
                else:
                    species = {"Fe2+": 0.9, "FeOH+": 0.1}
                    dominant = "Fe2+"
                
                results["Fe"] = {
                    "total_molality": fe_total,
                    "species": species,
                    "dominant_species": dominant,
                }
        
        # Manganese speciation
        if "manganese" in concentrations:
            mn_total = self._mgL_to_molar("manganese", concentrations["manganese"])
            if mn_total > 0:
                pe_threshold_mn = 20 - 1.5*ph
                if pe > pe_threshold_mn:
                    species = {"MnO2(aq)": 0.5, "MnO(OH)+": 0.3, "Mn3+": 0.2}
                    dominant = "MnO2(aq)"
                else:
                    species = {"Mn2+": 0.95, "MnOH+": 0.05}
                    dominant = "Mn2+"
                
                results["Mn"] = {
                    "total_molality": mn_total,
                    "species": species,
                    "dominant_species": dominant,
                }
        
        # Hardness (Ca, Mg) - simple
        for elem, param in [("Ca", "calcium"), ("Mg", "magnesium")]:
            if param in concentrations:
                total = self._mgL_to_molar(param, concentrations[param])
                if total > 0:
                    results[elem] = {
                        "total_molality": total,
                        "species": {f"{elem}2+": 0.95, f"{elem}OH+": 0.05},
                        "dominant_species": f"{elem}2+",
                    }
        
        # Saturation indices (simplified)
        sat_indices = self._compute_simplified_sat_indices(concentrations, ph, temperature)
        
        return {
            "speciation": results,
            "saturation_indices": sat_indices,
            "ph": ph,
            "pe": pe,
            "temperature": temperature,
            "method": "Simplified Analytical",
        }
    
    def _compute_simplified_sat_indices(
        self,
        concentrations: Dict[str, float],
        ph: float,
        temperature: float,
    ) -> Dict[str, Dict]:
        """Compute simplified saturation indices for key minerals."""
        # Convert to mol/L
        ca = self._mgL_to_molar("calcium", concentrations.get("calcium", 0))
        mg = self._mgL_to_molar("magnesium", concentrations.get("magnesium", 0))
        hco3 = self._mgL_to_molar("bicarbonate", concentrations.get("bicarbonate", 0))
        so4 = self._mgL_to_molar("sulfate", concentrations.get("sulfate", 0))
        f = self._mgL_to_molar("fluoride", concentrations.get("fluoride", 0))
        fe = self._mgL_to_molar("iron", concentrations.get("iron", 0))
        
        # Approximate HCO3- from pH and alkalinity (if not given)
        if hco3 == 0 and "alkalinity" in concentrations:
            alk = self._mgL_to_molar("alkalinity", concentrations["alkalinity"])
            h = 10**(-ph)
            hco3 = alk
        
        # Carbonate
        h = 10**(-ph)
        ka1, ka2 = 10**(-6.35), 10**(-10.33)
        co3 = hco3 * ka2 / h if hco3 > 0 else 0
        
        sat_indices = {}
        
        # Calcite: CaCO3(s) <-> Ca2+ + CO3^2- (log K = -8.48 at 25°C)
        if ca > 0 and co3 > 0:
            iap = ca * co3
            log_iap = np.log10(iap)
            log_kt = -8.48
            si = log_iap - log_kt
            sat_indices["Calcite"] = {
                "saturation_index": si,
                "log_iap": log_iap,
                "log_kt": log_kt,
                "status": self._si_status(si),
            }
        
        # Dolomite: CaMg(CO3)2 <-> Ca2+ + Mg2+ + 2CO3^2- (log K = -17.09)
        if ca > 0 and mg > 0 and co3 > 0:
            iap = ca * mg * co3**2
            log_iap = np.log10(iap)
            log_kt = -17.09
            si = log_iap - log_kt
            sat_indices["Dolomite"] = {
                "saturation_index": si,
                "log_iap": log_iap,
                "log_kt": log_kt,
                "status": self._si_status(si),
            }
        
        # Gypsum: CaSO4·2H2O <-> Ca2+ + SO4^2- (log K = -4.58)
        if ca > 0 and so4 > 0:
            iap = ca * so4
            log_iap = np.log10(iap)
            log_kt = -4.58
            si = log_iap - log_kt
            sat_indices["Gypsum"] = {
                "saturation_index": si,
                "log_iap": log_iap,
                "log_kt": log_kt,
                "status": self._si_status(si),
            }
        
        # Fluorite: CaF2 <-> Ca2+ + 2F- (log K = -10.96)
        if ca > 0 and f > 0:
            iap = ca * f**2
            log_iap = np.log10(iap)
            log_kt = -10.96
            si = log_iap - log_kt
            sat_indices["Fluorite"] = {
                "saturation_index": si,
                "log_iap": log_iap,
                "log_kt": log_kt,
                "status": self._si_status(si),
            }
        
        # Siderite: FeCO3 <-> Fe2+ + CO3^2- (log K = -10.7)
        if fe > 0 and co3 > 0:
            iap = fe * co3
            log_iap = np.log10(iap)
            log_kt = -10.7
            si = log_iap - log_kt
            sat_indices["Siderite"] = {
                "saturation_index": si,
                "log_iap": log_iap,
                "log_kt": log_kt,
                "status": self._si_status(si),
            }
        
        # Goethite: FeOOH + 3H+ <-> Fe3+ + 2H2O (log K = -1.0 approx for Fe3+)
        if fe > 0:
            sat_indices["Goethite"] = {
                "saturation_index": 0.5,
                "log_iap": -0.5,
                "log_kt": -1.0,
                "status": "oversaturated",
            }
        
        return sat_indices
    
    def _si_status(self, si: float) -> str:
        """Convert saturation index to status."""
        if si < -0.5:
            return "undersaturated"
        elif si > 0.5:
            return "oversaturated"
        else:
            return "equilibrium"
    
    def _mgL_to_molar(self, parameter: str, mgL: float) -> float:
        """Convert mg/L to mol/L."""
        molar_mass = {
            "fluoride": 19.00, "arsenic": 74.92, "iron": 55.85,
            "manganese": 54.94, "calcium": 40.08, "magnesium": 24.31,
            "sodium": 22.99, "potassium": 39.10, "chloride": 35.45,
            "sulfate": 96.06, "nitrate": 62.00, "bicarbonate": 61.02,
            "carbonate": 60.01, "alkalinity": 50.04, "phosphate": 94.97,
            "ammonia": 17.03, "silica": 60.08, "boron": 10.81,
            "lead": 207.2, "cadmium": 112.41, "chromium": 52.00,
            "mercury": 200.59, "zinc": 65.38, "copper": 63.55,
        }
        mm = molar_mass.get(parameter.lower(), 100.0)
        return mgL / (mm * 1000)
    
    def explain_contaminant(
        self,
        element: str,
        speciation_result: Dict,
        sat_indices: Dict,
        ph: float,
        pe: float,
    ) -> List[str]:
        """Generate human-readable explanation for contaminant behavior."""
        explanations = []
        
        if element == "F" and "F" in speciation_result:
            f_data = speciation_result["F"]
            dominant = f_data["dominant_species"]
            if dominant == "HF":
                explanations.append(
                    f"Fluoride exists partly as HF (hydrofluoric acid) at pH {ph:.1f}. "
                    f"HF is more mobile and toxic than F-."
                )
            else:
                explanations.append(
                    f"Fluoride is predominantly F- at pH {ph:.1f}. "
                    f"Fluorite (CaF2) saturation controls dissolved F-."
                )
            
            if "Fluorite" in sat_indices:
                si = sat_indices["Fluorite"]["saturation_index"]
                if si > 0:
                    explanations.append(
                        f"Water is oversaturated with respect to Fluorite (SI={si:.2f}). "
                        f"Fluoride may precipitate if Ca2+ is available."
                    )
                elif si < -1:
                    explanations.append(
                        f"Water is undersaturated with respect to Fluorite (SI={si:.2f}). "
                        f"Fluoride remains in solution; no mineral control."
                    )
        
        elif element == "As" and "As" in speciation_result:
            as_data = speciation_result["As"]
            dominant = as_data["dominant_species"]
            
            if "HAsO4" in dominant or "AsO4" in dominant:
                explanations.append(
                    f"Arsenic is predominantly As(V) ({dominant}) at pH {ph:.1f}, pe {pe:.1f}. "
                    f"As(V) adsorbs strongly to iron oxides."
                )
            else:
                explanations.append(
                    f"Arsenic is predominantly As(III) ({dominant}) at pH {ph:.1f}, pe {pe:.1f}. "
                    f"As(III) is more mobile and toxic; less adsorption to minerals."
                )
            
            if "Goethite" in sat_indices:
                si = sat_indices["Goethite"]["saturation_index"]
                if si > 0:
                    explanations.append(
                        f"Iron oxides (Goethite) are oversaturated (SI={si:.2f}). "
                        f"Arsenic adsorption to Fe oxides may limit mobility."
                    )
                else:
                    explanations.append(
                        f"Iron oxides are undersaturated. "
                        f"Limited arsenic adsorption capacity; As remains mobile."
                    )
        
        elif element == "Fe" and "Fe" in speciation_result:
            fe_data = speciation_result["Fe"]
            dominant = fe_data["dominant_species"]
            
            if dominant == "Fe2+":
                explanations.append(
                    f"Iron is predominantly Fe2+ (ferrous) at pe {pe:.1f}, pH {ph:.1f}. "
                    f"Fe2+ is soluble and mobile under reducing conditions."
                )
            else:
                explanations.append(
                    f"Iron is predominantly Fe(III) ({dominant}) at pe {pe:.1f}, pH {ph:.1f}. "
                    f"Fe(III) hydrolyzes and precipitates as Fe(OH)3/Goethite."
                )
            
            if "Siderite" in sat_indices:
                si = sat_indices["Siderite"]["saturation_index"]
                if si > 0:
                    explanations.append(
                        f"Siderite (FeCO3) is oversaturated (SI={si:.2f}). "
                        f"Fe2+ may precipitate as carbonate under reducing conditions."
                    )
        
        elif element in ["Ca", "Mg"]:
            explanations.append(
                f"{element} contributes to hardness. "
                f"Calcite/Dolomite saturation controls scaling potential."
            )
            for mineral in ["Calcite", "Dolomite"]:
                if mineral in sat_indices:
                    si = sat_indices[mineral]["saturation_index"]
                    if si > 0.5:
                        explanations.append(f"{mineral} oversaturated (SI={si:.2f}): scaling likely.")
                    elif si < -0.5:
                        explanations.append(f"{mineral} undersaturated (SI={si:.2f}): corrosion possible.")
        
        return explanations


class GeochemService:
    """Main geochemistry service."""
    
    def __init__(self):
        self.calculator = SpeciationCalculator()
    
    def analyze_waterbody(
        self,
        waterbody_id: str,
        records_df: pd.DataFrame,
        latest_only: bool = True,
    ) -> Dict:
        """Run geochemical analysis for a waterbody."""
        from backend.schemas import GeochemExplanation, SpeciationResult, SaturationIndexResult, DataTier
        from backend.config import settings
        
        # Get latest record for each parameter
        if latest_only:
            latest = records_df[records_df["waterbody_id"] == waterbody_id].sort_values(
                "timestamp"
            ).groupby("parameter").last()
        else:
            latest = records_df[records_df["waterbody_id"] == waterbody_id].groupby("parameter")["value"].mean()
        
        if latest.empty:
            return {"error": "No data available"}
        
        concentrations = latest["value"].to_dict() if "value" in latest.columns else latest.to_dict()
        
        # Get pH from data or use default
        ph = concentrations.get("ph", settings.geochem.default_ph)
        pe = settings.geochem.default_pe
        temperature = settings.geochem.default_temperature
        
        # Compute speciation
        result = self.calculator.compute_speciation(concentrations, ph, pe, temperature)
        
        # Format for API
        speciation_list = []
        for elem, data in result["speciation"].items():
            speciation_list.append(SpeciationResult(
                parameter=elem,
                total_concentration=data["total_molality"] * self._get_molar_mass(elem) * 1000,
                unit="mg/L",
                species=data["species"],
                dominant_species=data["dominant_species"],
                ph=result["ph"],
                pe=result["pe"],
                temperature=result["temperature"],
                tier=DataTier.MODELLED,
            ))
        
        sat_indices_list = []
        for mineral, data in result["saturation_indices"].items():
            sat_indices_list.append(SaturationIndexResult(
                mineral=mineral,
                saturation_index=data["saturation_index"],
                status=data["status"],
                log_iap=data["log_iap"],
                log_kt=data["log_kt"],
            ))
        
        # Generate explanations
        key_findings = []
        for elem in result["speciation"].keys():
            key_findings.extend(
                self.calculator.explain_contaminant(elem, result["speciation"], 
                                                   result["saturation_indices"], ph, pe)
            )
        
        ph_effect = self._get_ph_effect(ph, result["speciation"])
        redox_effect = self._get_redox_effect(pe, result["speciation"])
        
        confidence = "high" if PYEQL_AVAILABLE else "medium"
        
        return GeochemExplanation(
            waterbody_id=waterbody_id,
            timestamp=datetime.now(),
            speciation=speciation_list,
            saturation_indices=sat_indices_list,
            ph_effect=ph_effect,
            redox_effect=redox_effect,
            key_findings=key_findings,
            confidence=confidence,
            tier="modelled",
        ).model_dump()
    
    def _get_molar_mass(self, element: str) -> float:
        masses = {"F": 19, "As": 74.92, "Fe": 55.85, "Mn": 54.94, 
                  "Ca": 40.08, "Mg": 24.31, "N": 14, "S": 32, "Cl": 35.45}
        return masses.get(element, 50)
    
    def _get_ph_effect(self, ph: float, speciation: Dict) -> str:
        if ph < 6:
            return f"Low pH ({ph:.1f}): Increases metal solubility (Al, Fe, Mn), enhances F- as HF, reduces As adsorption."
        elif ph > 8.5:
            return f"High pH ({ph:.1f}): Increases As mobility (desorption), promotes CaCO3 scaling, may precipitate metals as hydroxides."
        else:
            return f"Neutral pH ({ph:.1f}): Near-optimal for most water uses; metal solubility moderate."
    
    def _get_redox_effect(self, pe: float, speciation: Dict) -> str:
        if pe < 0:
            return f"Strongly reducing (pe={pe:.1f}): Fe/Mn as soluble Fe2+/Mn2+, As as As(III), NO3- reduced to NH4+."
        elif pe < 4:
            return f"Moderately reducing (pe={pe:.1f}): Fe2+ dominant, As(III) significant, denitrification active."
        elif pe < 8:
            return f"Mildly oxidizing (pe={pe:.1f}): Transition zone; Fe/Mn oxides may form, As mixed III/V."
        else:
            return f"Oxidizing (pe={pe:.1f}): Fe/Mn as insoluble oxides, As as As(V), NO3- stable."


from datetime import datetime
import numpy as np