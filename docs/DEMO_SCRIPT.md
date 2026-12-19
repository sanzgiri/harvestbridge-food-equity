# HarvestBridge AI — 2.5-Minute Hackathon Demo Video Script

**Target Event:** Google Cloud Agents for Impact Digital Hackathon (Phase III)  
**Target Length:** 2 minutes 30 seconds  
**Live App URL:** https://harvestbridge-food-equity-102253373633.us-west1.run.app

---

## Scene 1: The Problem & Why Oregon → PNW → US (0:00 – 0:30)
**Visual:** Open HarvestBridge AI on **Oregon Pilot** view showing the dark geospatial map, KPI strip, and `BigQuery GIS` + `ADK + gemini-3.5-flash-lite` badges.

**Voiceover:**
> "Millions of Americans live in food deserts — yet most civic tools stop at static maps or simple pantry directories. Even worse, they almost only model urban walkability.
> Starting in **Oregon**, we face *both* extremes: urban transit deserts like East Portland's Rockwood corridor, and vast rural and frontier deserts like Malheur, Harney, and Klamath counties where families drive 25 to 50 miles for fresh groceries — and a single wildfire or winter pass closure cuts off supply.
> Meet **HarvestBridge AI**: a dual-mode multi-agent platform built with **Google ADK v2**, **Gemini**, **BigQuery GIS**, and **Cloud Run** that scales seamlessly from **Oregon → Pacific Northwest → all 50 US states**."

---

## Scene 2: Urban vs. Frontier Analysis & Single-Grocer Fragility (0:30 – 1:10)
**Visual:**
1. Click **"Rank Oregon urban vs rural/frontier food deserts"** chip.
2. Expand the **ADK Agent & GIS Tool Trace** showing `harvestbridge_coordinator` → `desert_analyst_agent` → `get_regional_overview` / `find_food_deserts` / `inspect_fragility_risks`.
3. Click the amber **Fragile Single-Grocer Alerts** KPI card.

**Voiceover:**
> "When a planner asks HarvestBridge to rank Oregon's deserts, our root ADK coordinator routes the request to our **Geospatial Analyst Agent**, which queries live BigQuery GIS tables backed by the full **USDA Food Access Research Atlas**, **US Census Gazetteer**, and **USDA SNAP Retailer Locator**.
> Beyond active food deserts, HarvestBridge introduces a **Food Desert Fragility Score** — an early-warning alert for low-income communities relying on a *single* anchor grocer, where one store closure instantly plunges thousands of families into a food desert."

---

## Scene 3: Counterfactual Intervention Simulator & USDA Grant Brief (1:10 – 1:55)
**Visual:**
1. Click **East Portland / Rockwood** on the map → click **"Simulate Mobile Pantry Here"** (or type *"Simulate a corner-store SNAP upgrade in Malheur County and draft a USDA HFFI grant brief"*).
2. Show the glowing dashed coverage radius circle + floating **Counterfactual Simulation HUD** (`Low-Income HH Lifted`, `Zero-Vehicle HH Reached`, `Cost / HH Lifted`, eligible USDA grants).
3. Switch scope pill from **Oregon Pilot** → **PNW (OR·WA·ID)** → **United States** to demonstrate instant nationwide scaling.

**Voiceover:**
> "Instead of stopping at diagnosis, HarvestBridge runs **agentic counterfactual simulations**. Dropping a mobile pantry hub or upgrading existing corner stores with SNAP and cold produce coolers computes exactly how many low-income and zero-vehicle households shift out of desert status, the estimated cost per household lifted, and automatically drafts a citation-ready **USDA HFFI or GusNIP grant brief** with exact 11-digit Census Tract FIPS codes.
> And because it's powered by BigQuery GIS on federal data, switching from **Oregon** to **Pacific Northwest** to the **entire United States** works in one click."

---

## Scene 4: Resident Navigator Mode & Architecture Wrap (1:55 – 2:30)
**Visual:**
1. Toggle mode switcher to **Resident Navigator**.
2. Click **"Find transit-accessible pantries near Rockwood (no car)"**.
3. Show map zooming to nearby pantries & Double Up Food Bucks markets with hours, transit lines, and languages spoken.
4. Flash architecture diagram (`ADK v2 Coordinator → 3 Specialist Sub-Agents → BigQuery GIS + Cloud Run`).

**Voiceover:**
> "Finally, the exact same data backbone powers **Resident Navigator Mode** — helping families without a car find transit-accessible food pantries, WIC grocers, and **Double Up Food Bucks** farmers markets that double their SNAP produce dollars.
> Built end-to-end with Google ADK v2, Gemini, BigQuery GIS, and Cloud Run, **HarvestBridge AI** turns open federal data into measurable food equity — starting in Oregon and scaling nationwide."
