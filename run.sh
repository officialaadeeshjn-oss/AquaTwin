#!/usr/bin/env bash
set -euo pipefail

echo "Starting AquaTwin v2..."
if [ ! -f "sample_data/records.parquet" ]; then
    python scripts/download_sample_data.py
fi
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
