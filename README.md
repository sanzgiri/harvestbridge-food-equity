# HarvestBridge AI — US Food Equity & Food Desert Multi-Agent System

**Google Cloud Agents for Impact Digital Hackathon — Food Equity Track**

* **Live App (Google Cloud Run `us-west1` + BigQuery GIS):** https://harvestbridge-food-equity-102253373633.us-west1.run.app
* **Live Health Endpoint:** https://harvestbridge-food-equity-102253373633.us-west1.run.app/api/health
* **GitHub Repository:** https://github.com/sanzgiri/harvestbridge-food-equity

### Documentation
* **[What, Why, and How (`docs/WHAT_WHY_HOW.md`)](docs/WHAT_WHY_HOW.md)** — Full problem statement, why Oregon → PNW → US matters, multi-agent ADK architecture, scoring & counterfactual math, and data provenance.
* **[Live ADK Evaluation Scorecard (`docs/EVAL_REPORT.md`)](docs/EVAL_REPORT.md)** — **8/8 (100%)** verified pass rate on live Cloud Run + BigQuery GIS across Planner, Grant Brief, 4-Way Compare, and Multilingual Resident tests.
* **[2.5-Minute Demo Script (`docs/DEMO_SCRIPT.md`)](docs/DEMO_SCRIPT.md)** — Shot-by-shot live demo walkthrough for judges.
* **[Status & Next Steps (`docs/NEXT_STEPS.md`)](docs/NEXT_STEPS.md)** — Completed milestones, January 2027 Phase III submission checklist, and remaining optional items.
* **[License (`LICENSE`)](LICENSE)** — Apache License 2.0.

---

## Nationwide Scale (Real 2025 Federal Data + Public BigQuery GIS)

Powered by:
* **2025 USDA ERS SNAP-Authorized Retailer Access Map (SRAM)** road driving-distance Census tracts (**82,986** tracts across all 50 states + DC)
* **Google BigQuery Public Dataset (`bigquery-public-data.geo_census_tracts`)** — **100% (82,986 / 82,986)** matched Census tract boundary polygons rendered directly on the map
* **2005–2025 USDA FNS SNAP Retailer Locator** — **248,752** active nationwide geocoded food resources (`44,088` supermarkets, `3,741` farmers markets, `25,255` SNAP grocers, `175,642` corner-store upgrade candidates + curated food pantries), spatially joined via BigQuery `ST_DWITHIN`

| Scope | Census Tracts + Polygons | Active Food Deserts | Geometry-Verified Fragile Single-Grocer Alerts | Residents in Food Deserts |
| :--- | ---: | ---: | ---: | ---: |
| **Oregon (Pilot)** | 998 | 202 (`182` urban · `20` rural/frontier) | 19 | 912,134 |
| **Pacific Northwest (OR · WA · ID)** | 3,230 | 719 (`648` urban · `71` rural/frontier) | 63+ | 3,209,453 |
| **United States (50 States + DC)** | **82,986** | **17,299** (`15,401` urban · `1,898` rural/frontier) | **2,828** | **69,277,138** |

---

## How to Use the Live Web App

Open **https://harvestbridge-food-equity-102253373633.us-west1.run.app** in any browser (no login required):

1. **Choose a Geographic Scope (Top Bar):**
   * **Oregon Pilot** (`998` tracts) → **PNW (OR·WA·ID)** (`3,230` tracts) → **United States** (`82,986` tracts).
   * Top KPI cards update live from BigQuery GIS aggregations; map markers highlight the highest-severity deserts (red/orange) and fragile single-grocer alerts (amber).
2. **Use Planner & Simulator Mode (Default):**
   * **Shaded Tract Polygons:** Toggle **Tract Polygons** in the map toolbar to view real Census tract boundary polygons from `bigquery-public-data.geo_census_tracts`.
   * **Click any tract polygon on the map** to inspect its exact 11-digit Census Tract FIPS, severity & fragility scores, SNAP/zero-vehicle counts, and click **Simulate Mobile Pantry Here**, **Compare All 4 Interventions (ROI)**, or **Download USDA Grant Brief (.md)**.
   * **Click the amber "Fragile Single-Grocer Alerts" KPI card** to immediately surface single-point-of-failure communities at risk of flipping into deserts if one supermarket closes.
   * **Chat with the ADK Multi-Agent Coordinator** using the quick-prompt chips or custom questions:
     * *"Rank Oregon urban vs rural/frontier food deserts"*
     * *"Show fragile single-grocer alerts in PNW"*
     * *"Compare all 4 interventions in Rockwood"*
     * *"Draft a USDA HFFI grant brief for Malheur County"*
   * Expand **ADK Agent & GIS Tool Trace** under any response to inspect which ADK sub-agents and BigQuery GIS tools ran.
3. **Switch to Resident Navigator Mode (Top Bar) — Multilingual (`EN · ES · RU · VI · NV`):**
   * Pick your language from the chat header dropdown (`English`, `Español`, `Русский`, `Tiếng Việt`, `Diné Bizaad`) and search any US city, neighborhood, or 5-digit ZIP code across all **248,752 active USDA SNAP retailers** + curated food pantries:
     * *"Find transit-accessible pantries near Rockwood (no car)"*
     * *"Busco bancos de comida o mercados con SNAP cerca de Rockwood sin carro"*
     * *"SNAP grocers & markets in ZIP 97233"*
     * *"Food pantries near Burns, OR"*

---

## REST API Usage Examples

You can also query the live Cloud Run backend directly:

```bash
BASE="https://harvestbridge-food-equity-102253373633.us-west1.run.app"

# 1. Health & active backend check
curl -s "$BASE/api/health"

# 2. Regional KPI rollup (scope: oregon | pnw | us)
curl -s "$BASE/api/summary?scope=oregon"

# 3. Top priority food deserts & fragile alerts
curl -s "$BASE/api/tracts?scope=pnw&status=priority&limit=10"

# 4. Run a 4-way counterfactual ROI comparison (BigQuery GIS ST_DWITHIN)
curl -s -X POST "$BASE/api/compare" \
  -H "Content-Type: application/json" \
  -d '{"target_query": "Rockwood"}'

# 5. Export a cited USDA HFFI / GusNIP grant brief (.md)
curl -s -X POST "$BASE/api/grant-brief" \
  -H "Content-Type: application/json" \
  -d '{"target_query": "Rockwood", "intervention_type": "corner_store_upgrade"}'

# 6. Chat with the live Google ADK v2 multi-agent system (supports language: en|es|ru|vi|nv)
curl -s -X POST "$BASE/api/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "Show fragile single-grocer alerts in Oregon", "mode": "planner", "scope": "oregon", "language": "en"}'
```

---

## Architecture

```mermaid
flowchart LR
    U[Planner / Resident Web UI<br/>Leaflet Map + Chat + Live ADK Trace] --> API[FastAPI Server<br/>Cloud Run us-west1]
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

## Local Development Setup (with `uv`)

### Prerequisites
* Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
* A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey) *(optional — without a key, the app still runs locally in deterministic tool mode)*

### Steps

```bash
git clone https://github.com/sanzgiri/harvestbridge-food-equity.git
cd harvestbridge-food-equity

# Activate uv environment and install dependencies
source "$HOME/.local/bin/env"   # if uv is installed in ~/.local/bin
uv sync

# Configure environment variables
cp .env.example .env
# Edit .env and set GOOGLE_API_KEY=your-key-here

# Load data (choose Option A for instant offline seed, or Option B for full US federal dataset)
# Option A: Curated 46 Oregon/PNW/US landmark tracts (instant, offline)
uv run python scripts/seed_local_db.py

# Option B: Full 2025 USDA ERS SRAM + 2023 US Census Gazetteer (82,986 US Census tracts)
uv run python scripts/fetch_usda_data.py --download

# Start the Map + Chat Web UI and FastAPI server
uv run uvicorn harvestbridge.api:app --reload --port 8080
# Visit http://127.0.0.1:8080

# Or launch Google ADK's built-in developer console
uv run adk web .

# Run automated test suite
uv run pytest -v
```

---

## Deploy to Your Own Google Cloud Project (BigQuery GIS + Cloud Run)

```bash
# 1. Authenticate with Google Cloud CLI
gcloud auth login
gcloud auth application-default login

# 2. Load 82,986 tracts into BigQuery GIS & deploy to Cloud Run (us-west1)
./scripts/deploy_cloud_run.sh YOUR_GCP_PROJECT_ID us-west1 YOUR_GEMINI_API_KEY
```

The deployment script enables `bigquery`, `aiplatform`, `run`, `cloudbuild`, and `artifactregistry`, creates `<project>.food_equity` with `GEOGRAPHY` columns (`ST_GEOGPOINT`), and deploys the container to Cloud Run.

---

## Project Structure

```text
├── src/harvestbridge/
│   ├── agents.py          # Google ADK v2 root coordinator + 3 specialist sub-agents
│   ├── tools.py           # 6 geospatial & counterfactual ADK tools + map-sync hooks
│   ├── runtime.py         # ADK Runner + InMemorySessionService + deterministic fallback
│   ├── data_layer.py      # BigQuery GIS repository + SQLite geospatial mirror
│   ├── api.py             # FastAPI REST endpoints + static UI server
│   ├── models.py          # Pydantic schemas & FIPS/ZIP validators
│   ├── seed_data.py       # Curated Oregon/PNW/US landmarks & food resource network
│   └── static/            # Interactive Leaflet Map + Dual-Mode Chat + Simulation HUD
├── food_equity_agent/
│   └── agent.py           # Standard `adk web` / `adk run` entry point (`root_agent`)
├── scripts/
│   ├── fetch_usda_data.py # Automated 2025 USDA ERS SRAM + Census Gazetteer ingestion
│   ├── load_bigquery.py   # Uploads tracts/resources to BigQuery GIS with GEOGRAPHY
│   ├── seed_local_db.py   # Seeds local SQLite mirror
│   └── deploy_cloud_run.sh# End-to-end GCP deployment script
├── docs/
│   ├── WHAT_WHY_HOW.md    # Detailed What / Why / How narrative & methodology
│   └── DEMO_SCRIPT.md     # 2.5-minute hackathon demo script
├── tests/                 # Automated pytest suite
├── Dockerfile             # Production Cloud Run container (uv + Python 3.12)
└── LICENSE                # Apache 2.0
```

---

## Data Sources & Attribution

* **USDA Economic Research Service (ERS)** — *2025 SNAP-Authorized Retailer Access Map (SRAM)* (General Tract Characteristics & Driving Distance datasets): https://www.ers.usda.gov/data-products/food-access-research-atlas/download-the-data/
* **U.S. Census Bureau** — *2023 National Census Tract Gazetteer Files*: https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2023_Gazetteer/
* **Regional Food Access Networks** — Oregon Food Bank, Double Up Food Bucks Oregon, WA SNAP Market Match, and regional community pantries.

## License

Licensed under the [Apache License 2.0](LICENSE).
