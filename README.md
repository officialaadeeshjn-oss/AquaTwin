# AquaTwin v2 - Mobile-First Water Body Digital Twin

A shareable-by-link web app that lets anyone tap a place on a map and instantly learn about nearby lakes and rivers: their past 5-7 years, today's usability, a 6-12 month forecast, health risk, and treatment design.

## Features (Phase 1 MVP)
- **Mobile-first map-first UI** - Tap anywhere to drop a pin, reverse geocode, find 3 nearest water bodies
- **Usability verdict** - Drinking / Bathing / Irrigation / Fishing / Not usable (BIS IS 10500, WHO, CPCB)
- **Contaminant report** - Exceedances with seasonal patterns and 7-year trends
- **Water Quality Index** - Weighted arithmetic WQI with district/city ranking
- **PDF reports** - One-click with verdict, charts, contaminants, data quality notes
- **Works offline** - 3+ pre-computed lakes (Jakkasandra, Bellandur, Kaikondrahalli in Bengaluru)
- **Honest data limits** - Every number carries tier badge (MEASURED/SATELLITE-DERIVED/INTERPOLATED/MODELLED) + confidence

## Quick Start

```bash
# 1. Create environment
conda env create -f environment.yml
conda activate aquatwin

# 2. Generate sample data (or use bundled)
python scripts/download_sample_data.py

# 3. Run backend
python -m uvicorn backend.main:app --reload --port 8000

# 4. Open frontend
# Option A: Serve frontend separately
cd frontend && python -m http.server 3000
# Option B: Backend serves frontend (configured)
# Open http://localhost:8000
```

## Project Structure

```
AquaTwin_v2/
├── backend/
│   ├── api/              # FastAPI routes
│   ├── services/         # Business logic
│   ├── data/             # Collectors, processors
│   ├── models/           # ML models (forecast, anomaly, WQI, health, bloom, whatif)
│   ├── geochem/          # PHREEQC/PyEQL speciation
│   ├── quantum/          # xtb binding energies
│   ├── reports/          # PDF generation
│   └── utils/            # Logging, helpers
├── frontend/
│   ├── index.html        # Main app
│   ├── assets/css/       # Styles
│   └── assets/js/        # Map, charts, UI modules
├── sample_data/          # Pre-computed results for 3+ lakes
├── scripts/              # Pipeline runners
├── tests/                # Unit tests
├── docs/                 # Documentation
├── .github/workflows/    # CI/CD
├── environment.yml       # Conda environment
├── requirements.txt      # Pip dependencies
├── config.yaml           # Configuration
└── Makefile              # Commands
```

## Data Sources

| Source | Parameters | Coverage | Tier |
|--------|------------|----------|------|
| OSM/Overpass | Water body outlines | Global | MEASURED |
| CPCB/NWMP | 20+ chem params | India stations | MEASURED |
| KSPCB/ENVIS | Local monitoring | Karnataka | MEASURED |
| India-WRIS | River levels | Basins | MEASURED |
| Sentinel-2 (Copernicus) | Turbidity, Chl-a, NDWI | Global (10m) | SATELLITE-DERIVED |
| Open-Meteo | Weather | Global | MEASURED |
| ESA WorldCover | Land use | Global | MEASURED |

**Limitations**: Satellites only detect color-related properties (turbidity, chlorophyll, area). Invisible contaminants (arsenic, fluoride, nitrate) use nearest stations + spatial interpolation and are labelled **ESTIMATED**.

## Configuration

All settings in `config.yaml` - standards, model parameters, UI settings, API endpoints.

## Deployment

### Render (Free)
1. Push to GitHub
2. Connect at dashboard.render.com → New → Blueprint
3. Auto-deploys on push

### Docker
```bash
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### Local Development
```bash
make dev
```

## Substitutions (from spec)

| Original | Replacement | Reason |
|----------|-------------|--------|
| Google Earth Engine | Copernicus Data Space / Sentinel Hub free | Free access |
| PHREEQC | PyEQL + analytical approximations | Pure Python |
| PySCF/ORCA | xtb (GFN2-xTB) | Fast, no license |
| Prophet | SARIMA (statsmodels) | No extra deps |
| ReportLab | WeasyPrint (HTML→PDF) | Modern CSS |
| 3Dmol.js | NGL Viewer (optional) | Better maintenance |

## License

MIT - For educational/research use. Not for regulatory decisions.