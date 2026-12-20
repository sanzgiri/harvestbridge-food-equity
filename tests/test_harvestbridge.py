"""Automated tests for HarvestBridge AI (data layer, ADK hierarchy, tools, and FastAPI)."""

from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from harvestbridge.agents import build_agent_hierarchy
from harvestbridge.api import app
from harvestbridge.data_layer import LocalSQLiteRepository
from harvestbridge.tools import (
    draft_grant_brief,
    find_food_deserts,
    find_resident_food_resources,
    inspect_fragility_risks,
    simulate_food_intervention,
)


def test_sqlite_repo_scopes_and_dual_desert_model(tmp_path: Path) -> None:
    repo = LocalSQLiteRepository(tmp_path / "test.db")
    or_sum = repo.summary_metrics("oregon")
    pnw_sum = repo.summary_metrics("pnw")
    us_sum = repo.summary_metrics("us")

    assert or_sum["total_tracts_monitored"] == 20
    assert or_sum["urban_desert_tracts"] >= 5
    assert or_sum["rural_frontier_desert_tracts"] >= 7
    assert or_sum["fragile_single_grocer_tracts"] >= 3

    assert pnw_sum["total_tracts_monitored"] > or_sum["total_tracts_monitored"]
    assert us_sum["total_tracts_monitored"] > pnw_sum["total_tracts_monitored"]


def test_fragility_and_counterfactual_simulation(tmp_path: Path) -> None:
    repo = LocalSQLiteRepository(tmp_path / "test_sim.db")
    fragile = repo.list_tracts(scope="oregon", status="fragile_single_grocer", sort_by="fragility_score")
    assert len(fragile) >= 3
    assert all(t.supermarkets_within_radius == 1 for t in fragile)

    # Simulate urban corner-store SNAP upgrade in Rockwood (Multnomah County, OR)
    rockwood = repo.get_tract("41051009804")
    assert rockwood is not None
    sim = repo.simulate_intervention(
        intervention_type="corner_store_upgrade",
        target_lat=rockwood.lat,
        target_lon=rockwood.lon,
        target_label=rockwood.community_name,
    )
    assert sim.low_income_households_lifted > 0
    assert sim.zero_vehicle_households_reached > 0
    assert sim.cost_per_household_lifted_usd > 0
    assert len(sim.upgrade_candidates_nearby) >= 1
    assert any("HFFI" in g for g in sim.recommended_grant_programs)


def test_adk_agent_hierarchy_and_entrypoint() -> None:
    root = build_agent_hierarchy()
    assert root.name == "harvestbridge_coordinator"
    sub_names = {a.name for a in root.sub_agents}
    assert sub_names == {
        "desert_analyst_agent",
        "intervention_planner_agent",
        "community_navigator_agent",
    }

    import food_equity_agent.agent as adk_entry

    assert adk_entry.root_agent.name == "harvestbridge_coordinator"


def test_adk_tool_functions() -> None:
    deserts = find_food_deserts(scope="oregon", urban_rural="frontier", limit=5)
    assert deserts["count"] >= 3

    frag = inspect_fragility_risks(scope="pnw", limit=6)
    assert frag["count"] >= 4

    sim = simulate_food_intervention(target_query="Malheur", intervention_type="mobile_pantry")
    assert "error" not in sim
    assert sim["low_income_households_lifted"] > 0

    brief = draft_grant_brief(target_query="Warm Springs", intervention_type="community_cold_hub")
    assert len(brief["cited_census_tracts_fips"]) >= 1
    assert brief["requested_annual_budget_usd"] == 145000

    res = find_resident_food_resources(location_query="Rockwood", needs_transit=True)
    assert res["count"] >= 1
    assert all(r["transit_accessible"] for r in res["resources"])


def test_fastapi_endpoints_and_dual_mode_chat() -> None:
    client = TestClient(app)

    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "HarvestBridge AI" in r_home.text

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_tracts = client.get("/api/tracts?scope=oregon")
    assert r_tracts.status_code == 200
    assert r_tracts.json()["count"] >= 20

    r_sim = client.post(
        "/api/simulate",
        json={"target_query": "Rockwood", "intervention_type": "mobile_pantry"},
    )
    assert r_sim.status_code == 200
    assert r_sim.json()["low_income_households_lifted"] > 0

    r_cmp = client.post("/api/compare", json={"target_query": "Rockwood"})
    assert r_cmp.status_code == 200
    assert len(r_cmp.json()["comparisons"]) == 4

    r_brief = client.post(
        "/api/grant-brief",
        json={"target_query": "Rockwood", "intervention_type": "corner_store_upgrade"},
    )
    assert r_brief.status_code == 200
    assert "# Grant Justification Brief:" in r_brief.json()["markdown_brief"]
    assert r_brief.json()["filename"].endswith(".md")

    # Planner mode chat
    r_plan = client.post(
        "/api/chat",
        json={"message": "Simulate a mobile pantry in Rockwood", "mode": "planner", "scope": "oregon"},
    )
    assert r_plan.status_code == 200
    body = r_plan.json()
    assert "Counterfactual Simulation" in body["reply"] or "Rockwood" in body["reply"]
    assert any(a["action_type"] == "show_simulation" for a in body["map_actions"])

    # Resident mode chat
    r_res = client.post(
        "/api/chat",
        json={"message": "Find transit-accessible pantries near Rockwood (no car)", "mode": "resident", "scope": "oregon"},
    )
    assert r_res.status_code == 200
    res_body = r_res.json()
    assert "SnowCap" in res_body["reply"] or "Rockwood" in res_body["reply"]
    assert any(a["action_type"] == "show_resources" for a in res_body["map_actions"])
