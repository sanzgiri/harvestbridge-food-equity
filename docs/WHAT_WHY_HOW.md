# HarvestBridge AI — What, Why, and How

**Live Deployment:** https://harvestbridge-food-equity-102253373633.us-west1.run.app  
**Source Repository:** https://github.com/sanzgiri/harvestbridge-food-equity  
**Hackathon Track:** Google Cloud *Agents for Impact Digital Hackathon* — Food Equity Pillar

---

## 1. WHAT Is HarvestBridge AI?

**HarvestBridge AI** is a dual-mode, multi-agent geospatial AI platform built with **Google Agent Development Kit (ADK v2)**, **Gemini (`gemini-3.5-flash-lite`)**, **BigQuery GIS**, and **Cloud Run** that diagnoses, simulates, and helps close food deserts across **Oregon → Pacific Northwest (OR, WA, ID) → All 50 US States + DC**.

It ingests **82,986 real 2025 USDA ERS SNAP-Authorized Retailer Access Map (SRAM)** road-driving-distance Census tracts joined with **U.S. Census Bureau 2023 Tract Gazetteer** coordinates and serves two audiences through one shared intelligence backbone:

1. **Planner & Policy Mode** *(for food banks, county health departments, municipal planners, and nonprofits)*:
   - Ranks active **urban transit deserts** alongside **rural, frontier, and tribal driving-distance deserts**.
   - Surfaces **Food Desert Fragility Alerts** — low-income tracts relying on a **single anchor grocer** that are one closure or disaster away from becoming a food desert.
   - Runs **Counterfactual Intervention Simulations** (`mobile_pantry`, `corner_store_upgrade`, `farmers_market_snap`, `community_cold_hub`) to estimate low-income & zero-vehicle households lifted, before→after severity, and cost per household.
   - Drafts citation-ready **USDA HFFI, GusNIP, and LFPA grant briefs** referencing exact 11-digit Census Tract FIPS codes.
2. **Resident Navigator Mode** *(for individuals and families experiencing food insecurity)*:
   - Finds nearby free food pantries, SNAP/WIC grocers, and **Double Up Food Bucks** farmers markets (which match SNAP dollars 1:1 for fresh produce).
   - Filters for **no-car / public-transit accessibility**, hours, and spoken languages.

---

## 2. WHY Does This Matter (and Why Now)?

### The Real-World Gap
Across the United States, our 2025 USDA ERS SRAM ingestion identifies:
- **17,299 active food-desert Census tracts** affecting **69,277,138 residents** (including **4.96M SNAP households** and **2.47M zero-vehicle households**).
- **2,282 "Fragile Single-Grocer" tracts** sitting on a knife's edge — one anchor grocery closure turns them into active deserts overnight.
- In our **Oregon pilot** alone: **202 active deserts** (182 urban, 20 rural/frontier) affecting **912,134 residents**, plus **26 fragile single-grocer alerts** across rural, coastal, and tribal corridors.

### Why Existing Tools Fall Short
1. **Static Maps Don't Optimize Decisions:** Traditional food-desert atlases label tracts red or green, leaving small rural nonprofits and food banks to manually guess where a mobile pantry or corner-store cold-case grant will have the highest impact.
2. **Urban-Only Blind Spot:** Most civic food-access tools model urban walking distance (0.5–1 mile). Starting in **Oregon & the PNW** forces the platform to solve *both* severe urban transit deserts (East Portland / Rockwood, South Tacoma, North Salem) **and** frontier/tribal 20–50 mile driving deserts (Malheur, Harney, Klamath, Warm Springs, Coos Tribal areas) with wildfire smoke and winter pass closure risks.
3. **Reactive Instead of Preventive:** Waiting until a rural town's last supermarket closes is far more expensive than stabilizing a **fragile single-grocer tract** early via cold-chain hubs or SNAP corner-store upgrades.
4. **Why Multi-Agent AI (Not Just SQL or a Chatbot)?** Solving food equity requires chaining distinct workflows dynamically in one conversation: querying BigQuery GIS → diagnosing root barriers (distance vs. vehicle access vs. SNAP gaps) → running spatial counterfactual simulations → citing exact Census FIPS in a grant brief → or switching seamlessly into compassionate resident navigation.

---

## 3. HOW HarvestBridge AI Works

### System Architecture

```mermaid
flowchart LR
    U[Planner & Resident Web UI<br/>Leaflet Map + Simulation HUD + ADK Trace] --> API[FastAPI Backend<br/>Google Cloud Run us-west1]
    API --> COORD[Google ADK v2 Root Coordinator<br/>harvestbridge_coordinator]
    COORD --> A1[desert_analyst_agent<br/>Urban/Frontier + Fragility Scoring]
    COORD --> A2[intervention_planner_agent<br/>Counterfactual GIS + Grant Briefs]
    COORD --> A3[community_navigator_agent<br/>Transit-First Pantry & SNAP Finder]

    A1 & A2 & A3 --> LLM[Gemini 3.5 Flash Lite]
    A1 & A2 & A3 --> REPO[Geospatial Repository Abstraction]
    REPO --> BQ[(Google BigQuery GIS<br/>82,986 Tracts · ST_GEOGPOINT / ST_DWITHIN)]
    REPO -. Offline Dev Mirror .-> SQL[(Local SQLite DB)]
```

### Multi-Agent ADK v2 Design (`src/harvestbridge/agents.py`)
* **`harvestbridge_coordinator` (`LlmAgent`):** Routes every turn (using user intent + active UI `[Context: mode=..., scope=...]`) to the right specialist sub-agent.
* **`desert_analyst_agent`:** Uses `get_regional_overview`, `find_food_deserts`, and `inspect_fragility_risks` to rank urban vs. rural/frontier deserts and single-grocer fragility risks.
* **`intervention_planner_agent`:** Uses `simulate_food_intervention` and `draft_grant_brief` to test interventions spatially, compare ROI (`$/household lifted`), surface nearby upgradeable corner stores, and draft cited grant proposals.
* **`community_navigator_agent`:** Uses `find_resident_food_resources` to match residents with nearby pantries, SNAP/WIC grocers, and Double Up Food Bucks markets with transit and language filters.

Every tool call emits two live side-channel outputs via Python `ContextVar`:
1. **ADK Agent & GIS Tool Trace** — rendered transparently in the UI under every assistant reply.
2. **Map Sync Actions** (`focus_tracts`, `show_simulation`, `show_resources`, `set_scope`) — automatically flying the map, highlighting cited tracts, and drawing counterfactual coverage rings.

### Scoring & Counterfactual Methodology
1. **Desert Severity Score (`0–100`):** Weighted composite of normalized driving distance to nearest supermarket (calibrated differently for urban vs. rural vs. frontier thresholds), tract poverty rate, zero-vehicle household share, SNAP household share, and urban transit deficit.
2. **Food Desert Fragility Score (`0–100`):** Highlights low-income tracts with `supermarkets_within_radius == 1`, weighted by poverty, zero-vehicle dependency, tribal/rural isolation, and regional climate/supply disruption risk (wildfire smoke, winter mountain pass closures, extreme heat).
3. **Counterfactual Intervention Simulator (`BigQuery ST_DWITHIN`):** Given a target site `(lat, lon)` and intervention model:
   - Applies an urban- or rural-calibrated service radius (e.g., `2 mi` urban / `15 mi` rural for `mobile_pantry`; `1.25 mi` / `8 mi` for `corner_store_upgrade`; `3 mi` / `25 mi` for `community_cold_hub`).
   - Queries all Census tracts within radius using BigQuery GIS `ST_DWITHIN(geom, ST_GEOGPOINT(@lon, @lat), @meters)`.
   - Computes distance-decayed low-income households lifted, zero-vehicle & SNAP households reached, before→after severity reduction, annual budget, and cost per household lifted (`$/HH`).
   - Logs every simulation to `harvestbridge-food-equity.food_equity.interventions_log` in BigQuery for auditability.

### Data Pipeline & Provenance (`scripts/fetch_usda_data.py` & `scripts/load_bigquery.py`)
* **2025 USDA ERS SRAM (SNAP-Authorized Retailer Access Map):** Joins `SRAM General Tract Characteristics Data.csv` (`POP2020`, `OHU2020`, `PovertyRate`, `MedianFamilyIncome`, `TractSNAP`, `TractHUNV`, `TractTribalArea`) with `SRAM Driving Distance Data.csv` (road-network driving-distance LILA indicators).
* **U.S. Census Bureau 2023 National Tract Gazetteer:** Provides exact 2020-era Census tract centroid coordinates (`INTPTLAT`, `INTPTLONG`) for 85,396 tracts.
* **BigQuery GIS Materialization:** Casts `tract_fips` (`LPAD(..., 11, '0')`) and `zip_code` (`LPAD(..., 5, '0')`) to zero-padded `STRING` and materializes native `GEOGRAPHY` points via `ST_GEOGPOINT(lon, lat) AS geom`.

### Deployment & Scalability
* Containerized via [Dockerfile](../Dockerfile) using `uv` and Python 3.12.
* Deployed serverlessly to **Google Cloud Run (`us-west1`, The Dalles, Oregon)** — scales to zero when idle and auto-scales under load, querying **BigQuery GIS** in sub-second SQL aggregations across all 82,986 US Census tracts.
