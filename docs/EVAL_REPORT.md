# HarvestBridge AI — Automated ADK Multi-Agent Evaluation Report

- **Evaluated Target:** https://harvestbridge-food-equity-102253373633.us-west1.run.app
- **Data Backend:** `bigquery_gis`
- **Timestamp:** 2026-12-20 04:00 UTC
- **Pass Rate:** **8/8 (100%)**
- **Average End-to-End Latency:** **6.8s**

| Case | Result | Mode | Sub-Agent Routing | GIS Tool Called | Grounded Citations | Latency | ADK Trace |
| :--- | :---: | :--- | :---: | :---: | :---: | ---: | :--- |
| `E1_oregon_urban_vs_frontier` | **PASS** | `adk_gemini` | OK | OK | OK | 7.78s | `agent:harvestbridge_coordinator`, `agent:desert_analyst_agent`, `find_food_deserts`, `find_food_deserts` |
| `E2_fragile_single_grocer_or` | **PASS** | `adk_gemini` | OK | OK | OK | 4.49s | `agent:harvestbridge_coordinator`, `agent:desert_analyst_agent`, `inspect_fragility_risks` |
| `E3_compare_4_interventions_rockwood` | **PASS** | `adk_gemini` | OK | OK | OK | 11.79s | `agent:harvestbridge_coordinator`, `agent:intervention_planner_agent`, `compare_food_interventions` |
| `E4_usda_grant_brief_malheur` | **PASS** | `adk_gemini` | OK | OK | OK | 5.62s | `agent:harvestbridge_coordinator`, `agent:intervention_planner_agent`, `simulate_food_intervention`, `draft_grant_brief` |
| `E5_pnw_regional_overview` | **PASS** | `adk_gemini` | OK | OK | OK | 6.33s | `agent:harvestbridge_coordinator`, `agent:desert_analyst_agent`, `get_regional_overview`, `inspect_fragility_risks` |
| `E6_resident_no_car_rockwood` | **PASS** | `adk_gemini` | OK | OK | OK | 6.08s | `agent:harvestbridge_coordinator`, `agent:community_navigator_agent`, `find_resident_food_resources` |
| `E7_resident_spanish_multilingual` | **PASS** | `adk_gemini` | OK | OK | OK | 7.0s | `agent:harvestbridge_coordinator`, `agent:community_navigator_agent`, `find_resident_food_resources` |
| `E8_us_nationwide_scale` | **PASS** | `adk_gemini` | OK | OK | OK | 5.33s | `agent:harvestbridge_coordinator`, `agent:desert_analyst_agent`, `get_regional_overview`, `find_food_deserts` |
