# HarvestBridge AI — US Food Equity & Food Desert Multi-Agent System

**Google Cloud Agents for Impact Digital Hackathon — Food Equity Track**  
**Live Deployment (Google Cloud Run `us-west1` + BigQuery GIS):** https://harvestbridge-food-equity-102253373633.us-west1.run.app

HarvestBridge AI is a dual-mode agentic AI platform built with **Google Agent Development Kit (ADK v2)**, **Gemini (`gemini-3.5-flash-lite`)**, **BigQuery GIS**, and **Cloud Run** to diagnose and close food deserts across **Oregon → Pacific Northwest (OR, WA, ID) → All 50 US States + DC**.

---

## Nationwide Scale (Real 2025 Federal Data)

Powered by the **2025 USDA Economic Research Service (ERS) SNAP-Authorized Retailer Access Map (SRAM)** road driving-distance dataset joined with the **U.S. Census Bureau 2023 National Tract Gazetteer**:

| Scope | Census Tracts Monitored | Active Food Deserts | Urban vs. Rural/Frontier | Fragile Single-Grocer Alerts | Residents in Food Deserts |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Oregon (Pilot)** | 998 | 202 | 182 urban · 20 rural/frontier | 26 | 912,134 |
| **Pacific Northwest (OR · WA · ID)** | 3,230 | 719 | 648 urban · 71 rural/frontier | 63 | 3,209,453 |
| **United States (50 States + DC)** | **82,986** | **17,299** | **15,401 urban · 1,898 rural/frontier** | **2,282** | **69,277,138** |

---

## What Makes HarvestBridge AI Different

1. **Urban + Rural/Frontier Dual-Desert Lens:** Unlike city-only walkability maps, HarvestBridge models both urban transit deserts (East Portland / Rockwood, South Tacoma, North Salem) and frontier/tribal driving-distance deserts (Malheur, Harney, Klamath, Warm Springs, Navajo Nation, Pine Ridge) using real road-network driving-distance flags.
2. **Food Desert Fragility Score (Early Warning):** Surfaces **2,282 single-grocer "near-desert" tracts nationwide** (26 in Oregon) that rely on a single anchor supermarket — where one store closure or wildfire/winter supply shock instantly plunges residents into food-desert status.
3. **Counterfactual Intervention Simulator (True Agentic Planning):** Simulates placing a `mobile_pantry`, upgrading existing corner stores (`corner_store_upgrade` with SNAP EBT + cold produce coolers), launching a `farmers_market_snap` (Double Up Food Bucks), or building a rural `community_cold_hub` — computing low-income & zero-vehicle households lifted, before→after severity, cost per household, and generating citation-ready **USDA HFFI / GusNIP / LFPA grant briefs** with exact 11-digit Census Tract FIPS codes.
4. **Closed-Loop Resident Navigator Mode:** Shares the exact same geospatial engine to help families (including no-car / transit-dependent residents) find nearby food pantries, WIC/SNAP grocers, and Double Up Food Bucks markets.

---

## Architecture

```mermaid
flowchart LR
    U[Planner / Resident Web UI<br/>Leaflet Map + Chat + Live ADK Trace] --> API[FastAPI Server<br/>Cloud Run]
    API --> COORD[Google ADK v2 Root Coordinator<br/>harvestbridge_coordinator]
    COORD --> A1[desert_analyst_agent<br/>Urban/Frontier + Fragility Scoring]
    COORD --> A2[intervention_planner_agent<br/>Counterfactual Simulator + Grant Briefs]
    COORD --> A3[community_navigator_agent<br/>Pantry / SNAP / Double Up Finder]

    A1 & A2 & A3 --> LLM[Gemini 3.5 Flash Lite<br/>Google AI / Vertex AI]
    A1 & A2 & A3 --> DATA[Geospatial Data Layer]
    DATA --> BQ[(Google BigQuery GIS<br/>ST_GEOGPOINT / ST_DWITHIN)]
    DATA -. Local Dev Fallback .-> SQL[(SQLite Geospatial Mirror<br/>82,986 Census Tracts)]
```

---

## Quick Start (Local with `uv`)

```bash
source "$HOME/.local/bin/env"
uv sync
cp .env.example .env
# Add GOOGLE_API_KEY (or set GOOGLE_GENAI_USE_VERTEXAI=TRUE + GOOGLE_CLOUD_PROJECT)

# Option A: Fast starter seed (46 curated Oregon/PNW/US landmark tracts)
uv run python scripts/seed_local_db.py

# Option B: Full nationwide 2025 USDA ERS SRAM + US Census Gazetteer (82,986 tracts)
uv run python scripts/fetch_usda_data.py --download

# Launch interactive Map + Chat Web UI + ADK API
uv run uvicorn harvestbridge.api:app --reload --port 8080
# Open http://127.0.0.1:8080

# Or launch Google ADK's built-in developer console
uv run adk web .
```

---

## Deploy to Google Cloud (BigQuery GIS + Cloud Run)

```bash
# Authenticate with your personal Google Cloud account
gcloud auth login
gcloud auth application-default login

# Enable APIs, upload 82,986 GIS tracts to BigQuery, and deploy to Cloud Run
./scripts/deploy_cloud_run.sh YOUR_GCP_PROJECT_ID us-west1
```

---

## Data Sources & Attribution

* **USDA Economic Research Service (ERS)** — *2025 SNAP-Authorized Retailer Access Map (SRAM)* (General Tract Characteristics & Driving Distance datasets): https://www.ers.usda.gov/data-products/food-access-research-atlas/download-the-data/
* **U.S. Census Bureau** — *2023 National Census Tract Gazetteer Files* (2020-era Census Tract centroids): https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2023_Gazetteer/
* **Oregon & PNW Regional Food Access Network** — Oregon Food Bank, Double Up Food Bucks Oregon, WA SNAP Market Match, and regional community food hubs.

## License

Licensed under the [Apache License 2.0](LICENSE).
