@echo off
echo Starting AquaTwin v2...
if not exist sample_data\records.parquet (
    python scripts\download_sample_data.py
)
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
