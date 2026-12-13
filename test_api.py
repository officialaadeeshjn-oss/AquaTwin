import requests

try:
    r = requests.get('http://localhost:8080/api/v1/waterbodies', timeout=10)
    print(f'Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Total: {data.get("total", 0)} stations')
        for wb in data.get('stations', []):
            print(f'  - {wb["name"]} ({wb["id"]}) - {wb.get("verdict", "N/A")} - WQI: {wb.get("wqi", "N/A")}')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')

# Test analysis endpoint
print("\n--- Testing Analysis ---")
try:
    r = requests.get('http://localhost:8080/api/v1/analysis/WB_JAKKASANDRA/verdict?years=5', timeout=10)
    print(f'Verdict Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Verdict: {data.get("verdict")}')
        print(f'Confidence: {data.get("confidence")}')
        print(f'Parameters checked: {data.get("parameters_checked")}')
        print(f'Parameters exceeding: {data.get("parameters_exceeding")}')
        print(f'Plain language: {data.get("plain_language")}')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')

# Test contaminants
print("\n--- Testing Contaminants ---")
try:
    r = requests.get('http://localhost:8080/api/v1/analysis/WB_JAKKASANDRA/contaminants?years=5', timeout=10)
    print(f'Contaminants Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Worst contaminants: {data.get("worst_contaminants")}')
        print(f'Parameters exceeding: {len(data.get("parameters", []))}')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')

# Test forecast
print("\n--- Testing Forecast ---")
try:
    r = requests.get('http://localhost:8080/api/v1/forecast/WB_JAKKASANDRA/ph?horizon_months=6', timeout=10)
    print(f'Forecast Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Parameter: {data.get("parameter")}')
        print(f'Model: {data.get("model_used")}')
        print(f'Horizon: {data.get("horizon_months")} months')
        print(f'Points: {len(data.get("points", []))}')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')

# Test treatment
print("\n--- Testing Treatment ---")
try:
    r = requests.get('http://localhost:8080/api/v1/treatment/WB_JAKKASANDRA/design?contaminant=fluoride', timeout=10)
    print(f'Treatment Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Target: {data.get("target_contaminant")}')
        print(f'Recommended: {data.get("recommended")}')
        print(f'Dose: {data.get("dose_mg_per_L")} mg/L')
        print(f'Cost: Rs{data.get("cost_per_1000L")}/1000L')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')

# Test health
print("\n--- Testing Health ---")
try:
    r = requests.get('http://localhost:8080/api/v1/health/WB_JAKKASANDRA', timeout=10)
    print(f'Health Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Adult Risk: {data.get("overall_risk_adult")} (HI: {data.get("cumulative_hq_adult")})')
        print(f'Child Risk: {data.get("overall_risk_child")} (HI: {data.get("cumulative_hq_child")})')
        print(f'Priority: {data.get("priority_contaminants")}')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')

# Test bloom
print("\n--- Testing Bloom ---")
try:
    r = requests.get('http://localhost:8080/api/v1/bloom/WB_JAKKASANDRA?forecast_days=14', timeout=10)
    print(f'Bloom Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Risk: {data.get("risk_level")} ({data.get("probability")*100:.0f}%)')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')

# Test whatif
print("\n--- Testing What-If ---")
try:
    r = requests.get('http://localhost:8080/api/v1/whatif/WB_JAKKASANDRA?scenario_id=sewage_reduction_50', timeout=10)
    print(f'What-If Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Scenario: {data.get("name")}')
        print(f'Projected WQI: {data.get("projected_wqi")}')
        print(f'Projected Verdict: {data.get("projected_verdict")}')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')

# Test ranking
print("\n--- Testing Ranking ---")
try:
    r = requests.get('http://localhost:8080/api/v1/analysis/ranking/district/Karnataka/Bengaluru%20Urban', timeout=10)
    print(f'Ranking Status: {r.status_code}')
    if r.status_code == 200:
        data = r.json()
        print(f'Region: {data.get("region")}')
        for i, w in enumerate(data.get('rankings', [])[:5]):
            print(f'  {i+1}. {w.get("waterbody_id")} - WQI: {w.get("wqi")} ({w.get("category")})')
    else:
        print(f'Error: {r.text[:500]}')
except Exception as e:
    print(f'Error: {e}')