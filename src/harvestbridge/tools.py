"""Google ADK Tool Functions for HarvestBridge AI.

Each tool queries the active geospatial repository (BigQuery GIS or local SQLite mirror)
and records structured trace + map-sync events via ContextVar so the Web UI stays
synchronized with every agent action.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

from harvestbridge.data_layer import get_repository
from harvestbridge.models import InterventionType, RegionScope


_TRACE_BUFFER: ContextVar[list[dict[str, Any]] | None] = ContextVar("trace_buffer", default=None)
_MAP_ACTION_BUFFER: ContextVar[list[dict[str, Any]] | None] = ContextVar("map_action_buffer", default=None)


def start_turn_capture() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    trace: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    _TRACE_BUFFER.set(trace)
    _MAP_ACTION_BUFFER.set(actions)
    return trace, actions


def _record_trace(tool_name: str, args: dict[str, Any], summary: str) -> None:
    buf = _TRACE_BUFFER.get()
    if buf is not None:
        buf.append({"tool": tool_name, "args": args, "summary": summary})


def _record_map_action(action_type: str, payload: dict[str, Any]) -> None:
    buf = _MAP_ACTION_BUFFER.get()
    if buf is not None:
        buf.append({"action_type": action_type, "payload": payload})


def _normalize_scope(scope: str) -> RegionScope:
    s = (scope or "oregon").strip().lower()
    if s in ("or", "oregon"):
        return "oregon"
    if s in ("pnw", "pacific northwest", "wa", "id"):
        return "pnw"
    return "us"


def _normalize_intervention(intervention_type: str) -> InterventionType:
    val = (intervention_type or "mobile_pantry").strip().lower().replace(" ", "_").replace("-", "_")
    if "corner" in val or "store" in val or "cooler" in val:
        return "corner_store_upgrade"
    if "farmer" in val or "market" in val or "double" in val:
        return "farmers_market_snap"
    if "cold" in val or "hub" in val or "warehouse" in val:
        return "community_cold_hub"
    return "mobile_pantry"


def get_regional_overview(scope: str = "oregon") -> dict[str, Any]:
    """Get high-level food equity & food-desert KPIs for a region scope.

    Args:
        scope: One of 'oregon' (pilot), 'pnw' (OR, WA, ID), or 'us' (all monitored US states).

    Returns:
        Dictionary of active desert counts, urban vs rural/frontier split, fragile single-grocer
        tracts, affected SNAP/zero-vehicle households, and food resource counts.
    """
    norm_scope = _normalize_scope(scope)
    repo = get_repository()
    summary = repo.summary_metrics(scope=norm_scope)
    _record_trace(
        "get_regional_overview",
        {"scope": norm_scope},
        f"Loaded {summary['total_tracts_monitored']} tracts ({summary['active_desert_tracts']} deserts, "
        f"{summary['fragile_single_grocer_tracts']} fragile) via {summary['backend']}.",
    )
    _record_map_action("set_scope", {"scope": norm_scope})
    return summary


def find_food_deserts(
    scope: str = "oregon",
    state: str = "",
    county: str = "",
    urban_rural: str = "",
    status: str = "",
    sort_by: str = "desert_severity_score",
    limit: int = 8,
) -> dict[str, Any]:
    """Query and rank food-desert or fragile census tracts across Oregon, PNW, or the US.

    Args:
        scope: Region scope ('oregon', 'pnw', or 'us'). Ignored if `state` is specified.
        state: Optional 2-letter US state abbreviation (e.g. 'OR', 'WA', 'ID', 'AZ', 'MI').
        county: Optional county name filter (e.g. 'Multnomah', 'Malheur', 'Yakima').
        urban_rural: Optional filter: 'urban', 'rural', or 'frontier'.
        status: Optional filter: 'severe_desert', 'moderate_desert', or 'fragile_single_grocer'.
        sort_by: Metric to rank by: 'desert_severity_score', 'fragility_score',
            'zero_vehicle_households', 'snap_households', 'nearest_supermarket_miles', or 'poverty_rate'.
        limit: Max tracts to return (1-20).

    Returns:
        Ranked list of matching census tracts with severity, fragility, demographics, and barriers.
    """
    norm_scope = _normalize_scope(scope)
    repo = get_repository()
    tracts = repo.list_tracts(
        scope=norm_scope,
        state=state.strip().upper() or None,
        county=county.strip() or None,
        urban_rural=urban_rural.strip().lower() or None,
        status=status.strip().lower() or None,
        sort_by=sort_by,
        limit=max(1, min(int(limit), 20)),
    )
    items = [t.model_dump() for t in tracts]
    _record_trace(
        "find_food_deserts",
        {"scope": norm_scope, "state": state, "county": county, "urban_rural": urban_rural, "sort_by": sort_by},
        f"Ranked {len(items)} tracts (top: {items[0]['community_name'] if items else 'none'}).",
    )
    if items:
        _record_map_action(
            "focus_tracts",
            {
                "tract_fips_list": [t["tract_fips"] for t in items],
                "center_lat": items[0]["lat"],
                "center_lon": items[0]["lon"],
            },
        )
    return {"backend": repo.backend_name, "count": len(items), "tracts": items}


def inspect_fragility_risks(scope: str = "oregon", limit: int = 6) -> dict[str, Any]:
    """Identify 'Food Desert Fragility' (single-point-of-failure) communities.

    Finds low-income tracts that rely on a SINGLE anchor supermarket, where one store closure
    or climate/supply disruption immediately pushes residents into food-desert status.

    Args:
        scope: Region scope ('oregon', 'pnw', or 'us').
        limit: Maximum fragile tracts to return.

    Returns:
        Ranked single-grocer fragile tracts with fragility_score, households at risk, and climate risk.
    """
    norm_scope = _normalize_scope(scope)
    repo = get_repository()
    tracts = repo.list_tracts(
        scope=norm_scope,
        status="fragile_single_grocer",
        sort_by="fragility_score",
        limit=max(1, min(int(limit), 15)),
    )
    items = [t.model_dump() for t in tracts]
    _record_trace(
        "inspect_fragility_risks",
        {"scope": norm_scope},
        f"Identified {len(items)} single-grocer fragile tracts at high risk of flipping into deserts.",
    )
    if items:
        _record_map_action(
            "focus_tracts",
            {
                "tract_fips_list": [t["tract_fips"] for t in items],
                "center_lat": items[0]["lat"],
                "center_lon": items[0]["lon"],
            },
        )
    return {
        "backend": repo.backend_name,
        "count": len(items),
        "fragile_tracts": items,
        "explanation": (
            "Fragile single-grocer tracts have only 1 supermarket within USDA access distance; "
            "a single closure or wildfire/winter supply shock instantly converts them into food deserts."
        ),
    }


def simulate_food_intervention(
    target_query: str,
    intervention_type: str = "mobile_pantry",
    coverage_radius_miles: float = 0.0,
) -> dict[str, Any]:
    """Run a counterfactual geospatial simulation of a food-equity intervention.

    Computes households lifted out of food-desert status, zero-vehicle & SNAP households reached,
    estimated annual cost, cost per household lifted, and nearby corner-store upgrade candidates.

    Args:
        target_query: Community name, county, or 11-digit tract FIPS (e.g. 'Rockwood', 'Malheur',
            '41051009804', 'South Tacoma', 'Pine Ridge').
        intervention_type: One of 'mobile_pantry', 'corner_store_upgrade',
            'farmers_market_snap', or 'community_cold_hub'.
        coverage_radius_miles: Optional custom radius in miles (0 uses urban/rural calibrated default).

    Returns:
        Counterfactual simulation report with before/after tract severity, ROI, and grant matches.
    """
    repo = get_repository()
    tract = repo.get_tract(target_query.strip()) or repo.find_tract_by_query(target_query)
    if tract is None:
        return {"error": f"Could not resolve target location '{target_query}' to a monitored census tract."}

    norm_type = _normalize_intervention(intervention_type)
    radius = float(coverage_radius_miles) if coverage_radius_miles and coverage_radius_miles > 0 else None
    sim = repo.simulate_intervention(
        intervention_type=norm_type,
        target_lat=tract.lat,
        target_lon=tract.lon,
        target_label=f"{tract.community_name} ({tract.county_name}, {tract.state_abbr})",
        coverage_radius_miles=radius,
    )
    data = sim.model_dump()
    _record_trace(
        "simulate_food_intervention",
        {"target_query": target_query, "intervention_type": norm_type},
        f"Simulated {norm_type} at {tract.community_name}: lifts {sim.low_income_households_lifted} "
        f"low-income HH at ${sim.cost_per_household_lifted_usd:.0f}/HH.",
    )
    _record_map_action("show_simulation", data)
    return data


def compare_food_interventions(target_query: str) -> dict[str, Any]:
    """Compare all 4 food-equity intervention models side-by-side at a target community or tract.

    Evaluates `corner_store_upgrade`, `farmers_market_snap`, `mobile_pantry`, and
    `community_cold_hub`, ranking them by cost per household lifted and total reach.

    Args:
        target_query: Community name, county, or 11-digit Census Tract FIPS.

    Returns:
        Side-by-side ROI table across all 4 intervention types with top-efficiency and top-reach winners.
    """
    repo = get_repository()
    tract = repo.get_tract(target_query.strip()) or repo.find_tract_by_query(target_query)
    if tract is None:
        return {"error": f"Could not resolve target location '{target_query}' to a monitored census tract."}

    label = f"{tract.community_name} ({tract.county_name}, {tract.state_abbr})"
    result = repo.compare_interventions(tract.lat, tract.lon, label)
    best = result["comparisons"][0]
    _record_trace(
        "compare_food_interventions",
        {"target_query": target_query},
        f"Compared 4 interventions at {tract.community_name}: best ROI is {best['intervention_type']} "
        f"(${best['cost_per_household_lifted_usd']:.0f}/HH); highest reach is {result['highest_total_reach']}.",
    )
    _record_map_action("show_comparison", result)
    return result


def draft_grant_brief(
    target_query: str,
    intervention_type: str = "mobile_pantry",
) -> dict[str, Any]:
    """Generate structured USDA HFFI / GusNIP / LFPA grant justification data for a target community.

    Args:
        target_query: Community, county, or tract FIPS (e.g. 'Malheur', 'Rockwood', 'Warm Springs').
        intervention_type: Intervention model ('mobile_pantry', 'corner_store_upgrade',
            'farmers_market_snap', or 'community_cold_hub').

    Returns:
        Grant-ready metrics, exact Census tract FIPS citations, equity rationale, budget ROI, and Markdown brief.
    """
    sim = simulate_food_intervention(target_query=target_query, intervention_type=intervention_type)
    if "error" in sim:
        return sim

    fips_codes = [t["tract_fips"] for t in sim["tracts_impacted"]]
    title = f"Closing Food Access Gaps in {sim['target_label']} via {sim['intervention_type'].replace('_', ' ').title()}"
    tract_lines = "\n".join(
        f"| `{t['tract_fips']}` | {t['community_name']} | {t['urban_rural']} | "
        f"{t['severity_before']} -> {t['severity_after']} | {t['low_income_households_lifted']:,} | {t['zero_vehicle_households_reached']:,} |"
        for t in sim["tracts_impacted"][:10]
    )
    cand_lines = "\n".join(
        f"- **{c['name']}** — {c['address']} ({c['notes']})"
        for c in sim.get("upgrade_candidates_nearby", [])[:5]
    ) or "- Partner with regional food bank / local county public health hub."

    markdown_brief = (
        f"# Grant Justification Brief: {title}\n\n"
        f"**Target Geography:** {sim['target_label']} (`{sim['target_lat']:.4f}, {sim['target_lon']:.4f}`)  \n"
        f"**Intervention Model:** `{sim['intervention_type']}` ({sim['coverage_radius_miles']} mile service radius)  \n"
        f"**Eligible Federal & State Grant Programs:** {', '.join(sim['recommended_grant_programs'])}  \n"
        f"**Cited Census Tract FIPS ({len(fips_codes)}):** `{'`, `'.join(fips_codes[:12])}`\n\n"
        f"## 1. Projected Equity & ROI Impact\n\n"
        f"| Metric | Projected Value |\n| :--- | ---: |\n"
        f"| Requested Annual Budget | ${sim['estimated_annual_cost_usd']:,} |\n"
        f"| Low-Income Households Lifted | {sim['low_income_households_lifted']:,} |\n"
        f"| Zero-Vehicle Households Reached | {sim['zero_vehicle_households_reached']:,} |\n"
        f"| SNAP Households Reached | {sim['snap_households_reached']:,} |\n"
        f"| Cost per Low-Income Household Lifted | ${sim['cost_per_household_lifted_usd']:,.2f} |\n"
        f"| Fragile Single-Grocer Tracts Stabilized | {sim['fragile_tracts_stabilized']} |\n\n"
        f"## 2. Impacted Census Tracts (2025 USDA ERS SRAM + US Census Gazetteer)\n\n"
        f"| Tract FIPS | Community | Type | Severity Before -> After | LI HH Lifted | Zero-Car HH |\n"
        f"| :--- | :--- | :--- | :--- | ---: | ---: |\n"
        f"{tract_lines}\n\n"
        f"## 3. Local Retail & Community Partners\n\n{cand_lines}\n\n"
        f"---\n*Generated by HarvestBridge AI (Google ADK v2 + Gemini + BigQuery GIS)*\n"
    )

    brief = {
        "grant_title": title,
        "eligible_programs": sim["recommended_grant_programs"],
        "cited_census_tracts_fips": fips_codes,
        "requested_annual_budget_usd": sim["estimated_annual_cost_usd"],
        "projected_outcomes": {
            "low_income_households_lifted": sim["low_income_households_lifted"],
            "zero_vehicle_households_reached": sim["zero_vehicle_households_reached"],
            "snap_households_reached": sim["snap_households_reached"],
            "cost_per_household_lifted_usd": sim["cost_per_household_lifted_usd"],
            "fragile_tracts_stabilized": sim["fragile_tracts_stabilized"],
        },
        "tracts_impacted": sim["tracts_impacted"],
        "upgrade_candidates_nearby": sim["upgrade_candidates_nearby"],
        "markdown_brief": markdown_brief,
    }
    _record_trace(
        "draft_grant_brief",
        {"target_query": target_query, "intervention_type": sim["intervention_type"]},
        f"Prepared grant brief citing {len(fips_codes)} tract(s) for {', '.join(sim['recommended_grant_programs'][:2])}.",
    )
    return brief


def find_resident_food_resources(
    location_query: str,
    needs_transit: bool = False,
    snap_only: bool = False,
    double_up_only: bool = False,
    fresh_produce_only: bool = False,
    max_miles: float = 25.0,
) -> dict[str, Any]:
    """Find accessible food pantries, SNAP/WIC grocers, and Double Up Food Bucks markets for residents.

    Args:
        location_query: City, neighborhood, county, ZIP code, or state (e.g. 'Rockwood', '97233',
            'Salem', 'Burns', 'Tacoma', 'Fresno', 'Detroit').
        needs_transit: Set True if the resident has no car and needs public-transit-accessible options.
        snap_only: Set True to show only locations accepting SNAP EBT.
        double_up_only: Set True to show only locations offering Double Up Food Bucks / SNAP match.
        fresh_produce_only: Set True to require fresh fruits & vegetables.
        max_miles: Search radius in miles around matched location.

    Returns:
        List of nearby food resources with addresses, hours, languages, transit access, and distances.
    """
    repo = get_repository()
    # First check direct text match on resources (city/county/ZIP)
    direct = repo.list_resources(
        scope="us",
        city_or_county=location_query.strip(),
        snap_only=snap_only,
        double_up_only=double_up_only,
        transit_only=needs_transit,
        fresh_produce_only=fresh_produce_only,
        limit=10,
    )
    # Exclude un-upgraded corner store candidates from resident recommendations unless nothing else matches
    resident_friendly = [r for r in direct if r.resource_type != "corner_store_candidate"]

    tract = repo.find_tract_by_query(location_query)
    if tract is not None:
        nearby = repo.list_resources(
            scope="us",
            snap_only=snap_only,
            double_up_only=double_up_only,
            transit_only=needs_transit,
            fresh_produce_only=fresh_produce_only,
            near_lat=tract.lat,
            near_lon=tract.lon,
            max_miles=max(5.0, float(max_miles)),
            limit=10,
        )
        nearby = [r for r in nearby if r.resource_type != "corner_store_candidate"]
        # Merge deduplicated, preferring distance-sorted nearby list
        seen = {r.resource_id for r in nearby}
        for r in resident_friendly:
            if r.resource_id not in seen:
                nearby.append(r)
                seen.add(r.resource_id)
        resources = nearby[:8]
    else:
        resources = resident_friendly[:8]

    items = [r.model_dump() for r in resources]
    _record_trace(
        "find_resident_food_resources",
        {
            "location_query": location_query,
            "needs_transit": needs_transit,
            "snap_only": snap_only,
            "double_up_only": double_up_only,
        },
        f"Found {len(items)} resident food resources near '{location_query}'.",
    )
    if items:
        _record_map_action(
            "show_resources",
            {
                "resources": items,
                "center_lat": items[0]["lat"],
                "center_lon": items[0]["lon"],
            },
        )
    return {
        "location_query": location_query,
        "matched_tract": tract.model_dump() if tract else None,
        "count": len(items),
        "resources": items,
    }
