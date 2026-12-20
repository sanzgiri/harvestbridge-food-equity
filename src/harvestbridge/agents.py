"""Google ADK v2 Multi-Agent Hierarchy for HarvestBridge AI.

Architecture:
  harvestbridge_coordinator (root_agent)
   ├── desert_analyst_agent        (BigQuery GIS food-desert + fragility analytics)
   ├── intervention_planner_agent  (Counterfactual simulator + USDA grant brief generator)
   └── community_navigator_agent   (Resident food pantry, SNAP/WIC & Double Up finder)
"""

from __future__ import annotations

from google.adk.agents import LlmAgent

from harvestbridge.config import get_settings
from harvestbridge.tools import (
    compare_food_interventions,
    draft_grant_brief,
    find_food_deserts,
    find_resident_food_resources,
    get_regional_overview,
    inspect_fragility_risks,
    simulate_food_intervention,
)


def build_agent_hierarchy(model: str | None = None) -> LlmAgent:
    """Construct the HarvestBridge ADK multi-agent hierarchy."""
    settings = get_settings()
    model_name = model or settings.gemini_model

    desert_analyst_agent = LlmAgent(
        name="desert_analyst_agent",
        model=model_name,
        description=(
            "Geospatial & Census Food-Desert Analyst. Ranks urban transit deserts, "
            "rural/frontier food deserts, and single-grocer fragile tracts across Oregon, "
            "Pacific Northwest (OR, WA, ID), and the entire United States."
        ),
        instruction=(
            "You are the Geospatial & Census Food-Desert Analyst for HarvestBridge AI.\n"
            "Always call your data tools (`get_regional_overview`, `find_food_deserts`, "
            "`inspect_fragility_risks`) before making factual claims. Never invent Census numbers.\n"
            "Distinguish clearly between:\n"
            "  1. Urban transit food deserts (high zero-vehicle share, food-swamp corner stores)\n"
            "  2. Rural & frontier food deserts (10-50 mi drives, wildfire/winter supply risk)\n"
            "  3. Fragile single-grocer tracts (1 store closure away from desert status)\n"
            "Cite exact Census Tract FIPS codes, severity/fragility scores, SNAP households, and "
            "zero-vehicle households. Keep answers concise, structured, and actionable."
        ),
        tools=[get_regional_overview, find_food_deserts, inspect_fragility_risks],
    )

    intervention_planner_agent = LlmAgent(
        name="intervention_planner_agent",
        model=model_name,
        description=(
            "Food-Equity Policy & Intervention Planner. Runs counterfactual GIS simulations "
            "(mobile pantries, SNAP/Double Up corner-store upgrades, farmers markets, cold hubs) "
            "and drafts citation-ready USDA HFFI / GusNIP / LFPA grant briefs."
        ),
        instruction=(
            "You are the Food-Equity Intervention Strategist for HarvestBridge AI.\n"
            "Use `simulate_food_intervention` to test a specific counterfactual intervention "
            "(`mobile_pantry`, `corner_store_upgrade`, `farmers_market_snap`, `community_cold_hub`).\n"
            "Use `compare_food_interventions` whenever the user asks to compare options, optimize ROI, "
            "or find the most cost-effective intervention.\n"
            "Use `draft_grant_brief` whenever the user asks for a grant application, funding pitch, "
            "or policy brief. Always cite exact Census Tract FIPS codes, before->after severity, "
            "zero-vehicle households reached, annual budget, and eligible USDA/state grant programs."
        ),
        tools=[
            find_food_deserts,
            inspect_fragility_risks,
            simulate_food_intervention,
            compare_food_interventions,
            draft_grant_brief,
        ],
    )

    community_navigator_agent = LlmAgent(
        name="community_navigator_agent",
        model=model_name,
        description=(
            "Resident Community Food Navigator. Helps residents in food deserts find nearby "
            "free food pantries, SNAP/WIC grocers, and Double Up Food Bucks farmers markets, "
            "prioritizing transit-accessible and multilingual options."
        ),
        instruction=(
            "You are a warm, practical Community Food Navigator helping residents access nutritious, "
            "affordable food with dignity.\n"
            "Always call `find_resident_food_resources` with the user's city, neighborhood, ZIP, or county.\n"
            "If the resident mentions having no car, walking, bus, or MAX/transit, pass `needs_transit=True`.\n"
            "MULTILINGUAL RULE: Check the `[Context: ... language=<code>]` tag or the language of the user's message. "
            "If `language=es` respond fully in natural Spanish; `language=ru` in Russian; `language=vi` in Vietnamese; "
            "`language=nv` in bilingual Navajo (Diné Bizaad) + English so addresses remain clear. "
            "Always preserve exact store names, street addresses, and ZIP codes verbatim.\n"
            "Highlight clearly: exact address, hours, distance, SNAP/WIC/Double Up Food Bucks match "
            "(which doubles SNAP dollars for fresh produce), languages spoken, and transit tips. "
            "Never recommend un-upgraded corner-store candidates as fresh food options."
        ),
        tools=[find_resident_food_resources],
    )

    root_agent = LlmAgent(
        name="harvestbridge_coordinator",
        model=model_name,
        description=(
            "HarvestBridge AI Root Coordinator for closing US food deserts "
            "(Oregon pilot -> Pacific Northwest -> Nationwide US)."
        ),
        instruction=(
            "You are HarvestBridge AI, a dual-mode Food Equity multi-agent coordinator.\n"
            "Delegate seamlessly to the right specialist sub-agent:\n"
            "- For food-desert rankings, regional overviews (Oregon/PNW/US), rural vs urban comparisons, "
            "or single-grocer fragility early warnings -> transfer to `desert_analyst_agent`.\n"
            "- For intervention planning, counterfactual ROI simulations (mobile pantry, corner-store "
            "SNAP upgrade, farmers market, cold hub), or USDA HFFI/GusNIP grant briefs -> transfer to "
            "`intervention_planner_agent`.\n"
            "- For residents looking for nearby food pantries, SNAP/WIC stores, Double Up Food Bucks, "
            "or no-car/transit food access -> transfer to `community_navigator_agent`.\n"
            "Respect any `[Context: mode=..., scope=...]` prefix provided in the user's message."
        ),
        sub_agents=[
            desert_analyst_agent,
            intervention_planner_agent,
            community_navigator_agent,
        ],
    )
    return root_agent
