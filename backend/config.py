"""
AquaTwin v2 Configuration Management
Loads from config.yaml with environment variable overrides.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class DataSettings(BaseModel):
    years_history: int = 7
    forecast_horizon_months: int = 12
    min_forecast_points: int = 24
    max_interpolation_gap_days: int = 90
    confidence_warning_threshold: float = 0.6
    nearby_radius_km: List[int] = [5, 10, 25]
    max_water_body_distance_km: int = 5


class StandardLimit(BaseModel):
    min: Optional[float] = None
    max: Optional[float] = None
    unit: str = ""


class DrinkingStandards(BaseModel):
    ph: StandardLimit = StandardLimit(min=6.5, max=8.5, unit="")
    tds: StandardLimit = StandardLimit(max=500, unit="mg/L")
    turbidity: StandardLimit = StandardLimit(max=1, unit="NTU")
    fluoride: StandardLimit = StandardLimit(max=1.0, unit="mg/L")
    arsenic: StandardLimit = StandardLimit(max=0.01, unit="mg/L")
    nitrate: StandardLimit = StandardLimit(max=45, unit="mg/L")
    iron: StandardLimit = StandardLimit(max=0.3, unit="mg/L")
    manganese: StandardLimit = StandardLimit(max=0.1, unit="mg/L")
    total_hardness: StandardLimit = StandardLimit(max=200, unit="mg/L CaCO3")
    calcium: StandardLimit = StandardLimit(max=75, unit="mg/L")
    magnesium: StandardLimit = StandardLimit(max=30, unit="mg/L")
    chloride: StandardLimit = StandardLimit(max=250, unit="mg/L")
    sulfate: StandardLimit = StandardLimit(max=200, unit="mg/L")
    total_coliform: StandardLimit = StandardLimit(max=0, unit="MPN/100ml")
    e_coli: StandardLimit = StandardLimit(max=0, unit="MPN/100ml")
    lead: StandardLimit = StandardLimit(max=0.01, unit="mg/L")
    cadmium: StandardLimit = StandardLimit(max=0.003, unit="mg/L")
    chromium: StandardLimit = StandardLimit(max=0.05, unit="mg/L")
    mercury: StandardLimit = StandardLimit(max=0.001, unit="mg/L")
    ammonia: StandardLimit = StandardLimit(max=0.5, unit="mg/L")
    phosphate: StandardLimit = StandardLimit(max=0.1, unit="mg/L")
    dissolved_oxygen: StandardLimit = StandardLimit(min=5, unit="mg/L")
    bod: StandardLimit = StandardLimit(max=5, unit="mg/L")
    cod: StandardLimit = StandardLimit(max=10, unit="mg/L")


class BathingStandards(BaseModel):
    ph: StandardLimit = StandardLimit(min=6.5, max=8.5, unit="")
    bod: StandardLimit = StandardLimit(max=3, unit="mg/L")
    dissolved_oxygen: StandardLimit = StandardLimit(min=5, unit="mg/L")
    fecal_coliform: StandardLimit = StandardLimit(max=500, unit="MPN/100ml")
    total_coliform: StandardLimit = StandardLimit(max=5000, unit="MPN/100ml")


class IrrigationStandards(BaseModel):
    ph: StandardLimit = StandardLimit(min=6.0, max=8.5, unit="")
    ec: StandardLimit = StandardLimit(max=2250, unit="µS/cm")
    sar: StandardLimit = StandardLimit(max=26, unit="")
    boron: StandardLimit = StandardLimit(max=2.0, unit="mg/L")
    chloride: StandardLimit = StandardLimit(max=600, unit="mg/L")
    sulfate: StandardLimit = StandardLimit(max=1000, unit="mg/L")
    nitrate: StandardLimit = StandardLimit(max=100, unit="mg/L")
    fluoride: StandardLimit = StandardLimit(max=1.0, unit="mg/L")


class FishingStandards(BaseModel):
    ph: StandardLimit = StandardLimit(min=6.5, max=8.5, unit="")
    dissolved_oxygen: StandardLimit = StandardLimit(min=4, unit="mg/L")
    bod: StandardLimit = StandardLimit(max=6, unit="mg/L")
    ammonia: StandardLimit = StandardLimit(max=1.0, unit="mg/L")


class StandardsSettings(BaseModel):
    drinking: DrinkingStandards = DrinkingStandards()
    bathing: BathingStandards = BathingStandards()
    irrigation: IrrigationStandards = IrrigationStandards()
    fishing: FishingStandards = FishingStandards()


class GeochemSettings(BaseModel):
    default_temperature: float = 25.0
    default_ph: float = 7.5
    default_pe: float = 4.0
    database: str = "minteq.v4.dat"
    target_elements: List[str] = ["F", "As", "Fe", "Mn", "Ca", "Mg", "N", "S", "Cl", "Pb", "Cd", "Cr", "Hg"]


class AdsorbentConfig(BaseModel):
    name: str
    formula: str
    surface: str


class ContaminantConfig(BaseModel):
    name: str
    formula: str
    charge: int


class QuantumSettings(BaseModel):
    method: str = "GFN2-xTB"
    solvent: str = "water"
    adsorbents: List[AdsorbentConfig] = [
        AdsorbentConfig(name="alumina", formula="Al2O3", surface="110"),
        AdsorbentConfig(name="iron_oxide", formula="Fe2O3", surface="001"),
        AdsorbentConfig(name="biochar", formula="C", surface="amorphous"),
        AdsorbentConfig(name="activated_carbon", formula="C", surface="amorphous"),
    ]
    contaminants: List[ContaminantConfig] = [
        ContaminantConfig(name="fluoride", formula="F-", charge=-1),
        ContaminantConfig(name="arsenate", formula="HAsO4^2-", charge=-2),
        ContaminantConfig(name="arsenite", formula="H3AsO3", charge=0),
        ContaminantConfig(name="nitrate", formula="NO3-", charge=-1),
        ContaminantConfig(name="lead", formula="Pb2+", charge=2),
        ContaminantConfig(name="cadmium", formula="Cd2+", charge=2),
    ]


class ExposureParams(BaseModel):
    body_weight: float
    water_intake: float
    exposure_frequency: int
    exposure_duration: int
    averaging_time_cancer: int
    averaging_time_noncancer: int


class HealthSettings(BaseModel):
    adult: ExposureParams = ExposureParams(
        body_weight=70.0, water_intake=2.0, exposure_frequency=365,
        exposure_duration=30, averaging_time_cancer=25550, averaging_time_noncancer=10950
    )
    child: ExposureParams = ExposureParams(
        body_weight=15.0, water_intake=1.0, exposure_frequency=365,
        exposure_duration=6, averaging_time_cancer=25550, averaging_time_noncancer=2190
    )
    reference_doses: Dict[str, float] = {
        "fluoride": 0.06, "arsenic": 0.0003, "nitrate": 1.6,
        "lead": 0.0035, "cadmium": 0.001, "chromium": 0.003, "mercury": 0.0001
    }
    cancer_slope_factors: Dict[str, float] = {"arsenic": 1.5, "chromium": 0.5}


class IsolationForestSettings(BaseModel):
    n_estimators: int = 100
    contamination: float = 0.05
    random_state: int = 42


class ChangePointSettings(BaseModel):
    model: str = "rbf"
    min_size: int = 30
    pen: float = 10


class AnomalySettings(BaseModel):
    isolation_forest: IsolationForestSettings = IsolationForestSettings()
    change_point: ChangePointSettings = ChangePointSettings()


class ForecastSettings(BaseModel):
    models: List[str] = ["sarima", "xgboost", "ensemble"]
    sarima_order: List[int] = [1, 1, 1]
    sarima_seasonal_order: List[int] = [1, 1, 1, 12]
    cv_folds: int = 5
    backtest_years: int = 1


class LangmuirSettings(BaseModel):
    max_concentration: float = 100
    n_points: int = 10


class KineticSettings(BaseModel):
    time_points: List[int] = [0, 5, 15, 30, 60, 120, 240, 480, 1440]


class TreatmentSettings(BaseModel):
    langmuir: LangmuirSettings = LangmuirSettings()
    kinetic: KineticSettings = KineticSettings()
    adsorbent_costs: Dict[str, float] = {
        "alumina": 2.5, "iron_oxide": 1.8, "biochar": 0.5, "activated_carbon": 3.0
    }
    target_removal: float = 0.95


class ReportSettings(BaseModel):
    output_dir: str = "./reports/output"
    logo_path: str = "./frontend/assets/images/logo.png"
    include_3d: bool = True
    currency: str = "INR"
    base_cost_per_kl: float = 50


class APISettings(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = True
    cors_origins: List[str] = [
        "http://localhost:3000", "http://localhost:8000",
        "http://127.0.0.1:3000", "http://127.0.0.1:8000"
    ]


class SatelliteSettings(BaseModel):
    bands: Dict[str, str] = {
        "blue": "B2", "green": "B3", "red": "B4",
        "nir": "B8", "swir1": "B11", "swir2": "B12"
    }
    indices: Dict[str, str] = {
        "ndwi": "(B3 - B8) / (B3 + B8)",
        "mndwi": "(B3 - B11) / (B3 + B11)",
        "ndci": "(B5 - B4) / (B5 + B4)",
        "turbidity": "(B4 - B3) / (B4 + B3)",
    }
    max_cloud_probability: int = 30
    composite_days: int = 16


class LoggingSettings(BaseModel):
    level: str = "INFO"
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    file: str = "./logs/aquatwin.log"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        extra="ignore",
    )
    
    data: DataSettings = DataSettings()
    standards: StandardsSettings = StandardsSettings()
    geochem: GeochemSettings = GeochemSettings()
    quantum: QuantumSettings = QuantumSettings()
    health: HealthSettings = HealthSettings()
    anomaly: AnomalySettings = AnomalySettings()
    forecast: ForecastSettings = ForecastSettings()
    treatment: TreatmentSettings = TreatmentSettings()
    report: ReportSettings = ReportSettings()
    api: APISettings = APISettings()
    satellite: SatelliteSettings = SatelliteSettings()
    logging: LoggingSettings = LoggingSettings()


def load_config(config_path: Optional[str] = None) -> Settings:
    """Load configuration from YAML file with env overrides."""
    if config_path is None:
        config_path = os.getenv("AQUATWIN_CONFIG", "config.yaml")
    
    path = Path(config_path)
    if path.exists():
        with open(path, "r") as f:
            yaml_data = yaml.safe_load(f)
        return Settings(**yaml_data) if yaml_data else Settings()
    return Settings()


# Global settings instance
settings = load_config()