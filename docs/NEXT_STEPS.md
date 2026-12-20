# HarvestBridge AI — Status, Submission Checklist & Next Steps

**Last Updated:** December 19, 2026  
**Live App:** https://harvestbridge-food-equity-102253373633.us-west1.run.app  
**GitHub Repo:** https://github.com/sanzgiri/harvestbridge-food-equity  
**GCP Project:** `harvestbridge-food-equity` (`us-west1`, personal account `sanzgiri@gmail.com`)

---

## 1. Completed Milestones

- [x] **Hackathon Pre-Registration:** Completed Google Cloud Phase III Digital Hackathon ("Save your spot") under personal/independent profile.
- [x] **Real 2025 Federal Data Ingestion:** Ingested **82,986 Census tracts** from the **2025 USDA ERS SRAM** road driving-distance dataset joined with **2023 U.S. Census Bureau National Tract Gazetteer** centroids (`998` OR · `3,230` PNW · `82,986` US).
- [x] **BigQuery GIS Production Database:** Loaded `census_food_deserts`, `food_resources`, and `interventions_log` into `harvestbridge-food-equity.food_equity` with native `GEOGRAPHY` (`ST_GEOGPOINT`) columns and zero-padded `STRING` FIPS/ZIP keys.
- [x] **Google ADK v2 Multi-Agent System:** Implemented `harvestbridge_coordinator` + 3 specialist sub-agents (`desert_analyst_agent`, `intervention_planner_agent`, `community_navigator_agent`) powered by `gemini-3.5-flash-lite` + `adk web` entry point.
- [x] **Dual-Mode Interactive Web App:** Deployed live on **Google Cloud Run (`us-west1`, Oregon)** with Leaflet dark map, KPI strip, Fragile Single-Grocer Alerts, Counterfactual Simulation HUD, and expandable ADK Agent & GIS Tool Trace.
- [x] **Public GitHub Repo & Docs:** Published [README.md](../README.md), [WHAT_WHY_HOW.md](WHAT_WHY_HOW.md), [DEMO_SCRIPT.md](DEMO_SCRIPT.md), [LICENSE](../LICENSE), and passing `pytest` suite (`5/5`).

---

## 2. Required Steps to Submit (January–March 2027)

1. **Watch for the Phase III Launch Email (January 2027)**
   - Review the official submission portal link, judging rubric, and any required Phase III datasets or Credly badge instructions from Google Cloud (`agents4impact.com` / `info@agents4impact.com`).
2. **Capture Screenshots & Record 2.5-Minute Demo Video**
   - Follow the shot-by-shot walkthrough in [DEMO_SCRIPT.md](DEMO_SCRIPT.md) directly on https://harvestbridge-food-equity-102253373633.us-west1.run.app.
   - Save 3–4 screenshots (`docs/screenshots/`) and embed them in `README.md` (Oregon Pilot, Rockwood/Malheur Counterfactual Simulation HUD, Nationwide US view, Resident Navigator mode).
3. **Submit Early in the Rolling Window**
   - Submit the live Cloud Run URL, public GitHub URL, demo video link, and write-up (adapted directly from [WHAT_WHY_HOW.md](WHAT_WHY_HOW.md)).

---

## 3. Recommended High-Impact Upgrades (Before Submitting)

### Priority A — Data & Visual Impact (Completed!)
- [x] **Real Census Tract Polygons (`bigquery-public-data.geo_census_tracts`):** Joined **100% (82,986 / 82,986)** Census tract boundary polygons into `tract_boundaries` and rendered shaded GeoJSON polygons in Leaflet.
- [x] **Full Nationwide USDA SNAP Retailer Network:** Ingested **248,752 active nationwide SNAP retailers** (`44,088` supermarkets, `3,741` farmers markets, `25,255` grocers, `175,642` corner-store upgrade candidates) + ran S2-indexed BigQuery `ST_DWITHIN` join across all 82,986 tracts (`2,828` geometry-verified fragile single-grocer tracts nationwide).
- [x] **4-Way Intervention Compare & 1-Click Grant Brief Export:** Added `/api/compare`, `/api/grant-brief`, ADK tool `compare_food_interventions`, Simulation HUD ROI comparison table, and 1-click `.md` grant brief download.

### Priority B — Production Hardening & Cost Safety
- [x] **Cloud Run Instance Cap:** Deployed revision `harvestbridge-food-equity-00003-jjw` with `--max-instances=3` and dynamic urban/rural BigQuery simulation radius calibration.
- [ ] **Set a GCP Billing Budget Alert:** In Google Cloud Console → Billing (`Ashu GCP`), set a monthly alert (e.g., `$15` / `$25`).
- [ ] **Move `GOOGLE_API_KEY` to Secret Manager (or Vertex AI IAM):** Replace the Cloud Run env var with Google Cloud Secret Manager (`--set-secrets`) or Vertex AI IAM auth.
- [ ] **Enable ADK Context Caching:** Configure `context_cache_config` on the ADK `App` to reduce latency and token cost across multi-agent transfers.

### Priority C — Equity & Evaluation (Completed!)
- [x] **Multilingual Resident Navigator:** Added `EN · ES · RU · VI · NV` language selector wired through FastAPI → ADK `community_navigator_agent`.
- [x] **Automated Evaluation Suite:** Built `scripts/eval_agents.py` and verified **8/8 (100%) pass rate** against live Cloud Run + BigQuery GIS — published in [EVAL_REPORT.md](EVAL_REPORT.md).
