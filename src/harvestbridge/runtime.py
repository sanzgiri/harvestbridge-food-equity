"""ADK Runner execution + deterministic tool-backed fallback when LLM keys are not set."""

from __future__ import annotations

import os
import re
import uuid
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from harvestbridge.agents import build_agent_hierarchy
from harvestbridge.config import get_settings
from harvestbridge.data_layer import get_repository
from harvestbridge.models import AgentMode, ChatResponse, MapAction, RegionScope
from harvestbridge.tools import (
    compare_food_interventions,
    draft_grant_brief,
    find_food_deserts,
    find_resident_food_resources,
    get_regional_overview,
    inspect_fragility_risks,
    simulate_food_intervention,
    start_turn_capture,
)


APP_NAME = "harvestbridge_food_equity"


class AgentRuntime:
    """Manages ADK Runner sessions and routes chat turns cleanly."""

    def __init__(self) -> None:
        self.session_service = InMemorySessionService()
        self._runner: Runner | None = None

    def _ensure_runner(self) -> Runner:
        if self._runner is None:
            settings = get_settings()
            if settings.google_api_key and not os.environ.get("GOOGLE_API_KEY"):
                os.environ["GOOGLE_API_KEY"] = settings.google_api_key
            if settings.google_genai_use_vertexai:
                os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "TRUE"
                if settings.google_cloud_project:
                    os.environ["GOOGLE_CLOUD_PROJECT"] = settings.google_cloud_project
                os.environ["GOOGLE_CLOUD_LOCATION"] = settings.google_cloud_location
            agent = build_agent_hierarchy(model=settings.gemini_model)
            self._runner = Runner(
                app_name=APP_NAME,
                agent=agent,
                session_service=self.session_service,
                auto_create_session=True,
            )
        return self._runner

    async def chat(
        self,
        message: str,
        mode: AgentMode = "planner",
        scope: RegionScope = "oregon",
        language: str = "en",
        session_id: str | None = None,
    ) -> ChatResponse:
        sid = session_id or f"sess-{uuid.uuid4().hex[:10]}"
        settings = get_settings()
        repo = get_repository()
        trace, raw_actions = start_turn_capture()

        if settings.llm_configured:
            try:
                reply = await self._run_adk_gemini(message, mode, scope, language, sid, trace)
                return ChatResponse(
                    reply=reply,
                    session_id=sid,
                    mode=mode,
                    scope=scope,
                    backend=repo.backend_name,
                    llm_mode="adk_gemini",
                    agent_trace=trace,
                    map_actions=[MapAction(**a) for a in raw_actions],
                )
            except Exception as exc:
                trace.append(
                    {
                        "tool": "adk_runtime_notice",
                        "args": {},
                        "summary": f"Gemini call unavailable ({type(exc).__name__}); served deterministic tool response.",
                    }
                )

        # Deterministic tool-backed fallback (executes the exact same ADK tool functions!)
        reply = self._run_deterministic_fallback(message, mode, scope)
        return ChatResponse(
            reply=reply,
            session_id=sid,
            mode=mode,
            scope=scope,
            backend=repo.backend_name,
            llm_mode="deterministic_fallback",
            agent_trace=trace,
            map_actions=[MapAction(**a) for a in raw_actions],
        )

    async def _run_adk_gemini(
        self,
        message: str,
        mode: AgentMode,
        scope: RegionScope,
        language: str,
        session_id: str,
        trace: list[dict[str, Any]],
    ) -> str:
        runner = self._ensure_runner()
        enriched = f"[Context: mode={mode}, scope={scope}, language={language}]\n{message}"
        content = types.Content(role="user", parts=[types.Part.from_text(text=enriched)])

        final_parts: list[str] = []
        seen_agents: set[str] = set()

        async for event in runner.run_async(
            user_id="web_user",
            session_id=session_id,
            new_message=content,
        ):
            author = getattr(event, "author", None)
            if author and author not in ("user", "web_user") and author not in seen_agents:
                seen_agents.add(author)
                trace.append({"tool": f"agent:{author}", "args": {}, "summary": f"Activated ADK agent `{author}`"})

            ev_content = getattr(event, "content", None)
            if ev_content and getattr(ev_content, "parts", None):
                for part in ev_content.parts:
                    text = getattr(part, "text", None)
                    if text and event.is_final_response():
                        final_parts.append(text)

        return "\n".join(final_parts).strip() or "I completed the analysis using the geospatial tools."

    def _run_deterministic_fallback(
        self,
        message: str,
        mode: AgentMode,
        scope: RegionScope,
    ) -> str:
        text = message.lower()

        # Detect explicit scope override in prompt
        eff_scope: RegionScope = scope
        if any(k in text for k in ("nationwide", "national", "all of us", "across the us", "united states")):
            eff_scope = "us"
        elif any(k in text for k in ("pnw", "pacific northwest", "washington", "idaho")):
            eff_scope = "pnw"
        elif "oregon" in text:
            eff_scope = "oregon"

        # 1. Resident Navigator mode or explicit resident food-lookup request
        is_planner_action = any(
            k in text
            for k in (
                "simulate",
                "intervention",
                "grant",
                "hffi",
                "gusnip",
                "lfpa",
                "fragil",
                "single grocer",
                "single-grocer",
                "rank ",
                "compare ",
                "upgrade",
                "mobile pantry",
                "cold hub",
            )
        )
        if mode == "resident" or (
            not is_planner_action
            and any(
                k in text
                for k in ("pantry", "pantries", "near ", "no car", "without a car", "double up", "wic", "where can i")
            )
        ):
            loc = self._extract_location(message) or ("Rockwood" if eff_scope == "oregon" else "Tacoma")
            needs_transit = any(k in text for k in ("no car", "without a car", "bus", "transit", "walk", "max"))
            snap_only = "snap" in text and "pantry" not in text
            double_up = "double up" in text
            res = find_resident_food_resources(
                location_query=loc,
                needs_transit=needs_transit,
                snap_only=snap_only,
                double_up_only=double_up,
            )
            items = res["resources"]
            if not items:
                return (
                    f"I couldn't find exact local entries matching **{loc}** with those strict filters. "
                    "Try searching a nearby Oregon/PNW/US city (e.g., *Rockwood*, *Salem*, *Burns*, *Tacoma*, *Yakima*, *Fresno*, *Detroit*)."
                )
            lines = [
                f"### Accessible Food Resources near **{loc}**"
                + (" *(Transit-Accessible Filter Active)*" if needs_transit else ""),
                "",
            ]
            for r in items[:5]:
                badges = []
                if r["resource_type"] == "food_pantry":
                    badges.append("Free Pantry")
                if r["accepts_snap"]:
                    badges.append("SNAP")
                if r["accepts_wic"]:
                    badges.append("WIC")
                if r["double_up_food_bucks"]:
                    badges.append("Double Up Food Bucks 2x")
                if r["transit_accessible"]:
                    badges.append("Transit OK")
                dist_str = f" — **{r['distance_miles']} mi**" if r.get("distance_miles") is not None else ""
                lines.append(
                    f"- **{r['name']}**{dist_str} ({', '.join(badges)})\n"
                    f"  - Address: {r['address']}\n"
                    f"  - Hours: {r['hours']} | Languages: {r['languages']}\n"
                    f"  - Tip: {r['notes']}"
                )
            return "\n".join(lines)

        # 2. Grant brief generation
        if any(k in text for k in ("grant", "hffi", "gusnip", "lfpa", "funding brief", "proposal")):
            target = self._extract_location(message) or ("Malheur" if eff_scope == "oregon" else "Rockwood")
            itype = self._detect_intervention_type(text)
            brief = draft_grant_brief(target_query=target, intervention_type=itype)
            if "error" in brief:
                return brief["error"]
            out = brief["projected_outcomes"]
            return (
                f"### Grant Justification Brief: {brief['grant_title']}\n\n"
                f"**Eligible Programs:** {', '.join(brief['eligible_programs'])}\n"
                f"**Cited Census Tract FIPS:** `{', '.join(brief['cited_census_tracts_fips'])}`\n"
                f"**Annual Budget Request:** **${brief['requested_annual_budget_usd']:,}**\n\n"
                f"**Projected Counterfactual Impact:**\n"
                f"- Low-income households lifted out of desert status: **{out['low_income_households_lifted']:,}**\n"
                f"- Zero-vehicle households reached: **{out['zero_vehicle_households_reached']:,}**\n"
                f"- SNAP households reached: **{out['snap_households_reached']:,}**\n"
                f"- Cost efficiency: **${out['cost_per_household_lifted_usd']:,.2f} per household lifted**\n"
                f"- Fragile single-grocer tracts stabilized: **{out['fragile_tracts_stabilized']}**"
            )

        # 2b. 4-Way Intervention Comparison
        if "compare" in text and any(k in text for k in ("intervention", "option", "all 4", "roi", "mobile", "corner")):
            target = self._extract_location(message) or ("Rockwood" if eff_scope == "oregon" else "South Tacoma")
            cmp = compare_food_interventions(target_query=target)
            if "error" in cmp:
                return cmp["error"]
            rows_md = "\n".join(
                f"| `{c['intervention_type']}` | ${c['estimated_annual_cost_usd']:,} | "
                f"{c['low_income_households_lifted']:,} | {c['zero_vehicle_households_reached']:,} | "
                f"**${c['cost_per_household_lifted_usd']:,.2f}** |"
                for c in cmp["comparisons"]
            )
            return (
                f"### 4-Way Intervention ROI Comparison — {cmp['target_label']}\n\n"
                f"| Intervention | Annual Cost | LI HH Lifted | Zero-Car HH | Cost / HH |\n"
                f"| :--- | ---: | ---: | ---: | ---: |\n{rows_md}\n\n"
                f"- **Best Cost Efficiency:** `{cmp['best_cost_efficiency']}`\n"
                f"- **Highest Total Reach:** `{cmp['highest_total_reach']}`"
            )

        # 3. Counterfactual intervention simulation
        if any(k in text for k in ("simulate", "intervention", "mobile pantry", "corner store", "cold hub", "farmers market", "upgrade")):
            target = self._extract_location(message) or ("Rockwood" if eff_scope == "oregon" else "South Tacoma")
            itype = self._detect_intervention_type(text)
            sim = simulate_food_intervention(target_query=target, intervention_type=itype)
            if "error" in sim:
                return sim["error"]
            tracts_md = "\n".join(
                f"- **{t['community_name']}** (`{t['tract_fips']}`, {t['urban_rural']}): "
                f"severity **{t['severity_before']} -> {t['severity_after']}**, "
                f"lifts **{t['low_income_households_lifted']}** low-income HH ({t['zero_vehicle_households_reached']} zero-vehicle)"
                for t in sim["tracts_impacted"][:4]
            )
            candidates_md = ""
            if sim["upgrade_candidates_nearby"]:
                c_list = "\n".join(
                    f"  - *{c['name']}* ({c['address']}) — {c['notes']}"
                    for c in sim["upgrade_candidates_nearby"][:2]
                )
                candidates_md = f"\n\n**Upgradeable Corner Stores Nearby:**\n{c_list}"
            return (
                f"### Counterfactual Simulation: `{sim['intervention_type']}` at {sim['target_label']}\n\n"
                f"- **Coverage Radius:** {sim['coverage_radius_miles']} miles\n"
                f"- **Estimated Annual Cost:** ${sim['estimated_annual_cost_usd']:,}\n"
                f"- **Low-Income Households Lifted:** **{sim['low_income_households_lifted']:,}** "
                f"(**${sim['cost_per_household_lifted_usd']:,.2f}/HH**)\n"
                f"- **Zero-Vehicle / SNAP Households Reached:** {sim['zero_vehicle_households_reached']:,} zero-car / "
                f"{sim['snap_households_reached']:,} SNAP\n\n"
                f"**Tracts Impacted:**\n{tracts_md}{candidates_md}\n\n"
                f"*The intervention coverage ring is now plotted on the map.*"
            )

        # 4. Fragility / single-grocer early warning
        if any(k in text for k in ("fragil", "single grocer", "single-grocer", "closure", "at risk", "near desert", "warning")):
            res = inspect_fragility_risks(scope=eff_scope, limit=6)
            lines = [
                f"### Food Desert Fragility Alert ({eff_scope.upper()}) — Single-Grocer Early Warning",
                res["explanation"],
                "",
            ]
            for t in res["fragile_tracts"]:
                lines.append(
                    f"- **{t['community_name']}** ({t['county_name']}, {t['state_abbr']} | `{t['tract_fips']}`): "
                    f"Fragility **{t['fragility_score']}/100**, {t['households']:,} HH "
                    f"({t['zero_vehicle_households']:,} zero-car), climate shock risk: **{t['climate_disruption_risk']}**"
                )
            return "\n".join(lines)

        # 5. Default: Regional overview + top ranked deserts (urban vs rural/frontier)
        overview = get_regional_overview(scope=eff_scope)
        urban_rural_filter = ""
        if "frontier" in text:
            urban_rural_filter = "frontier"
        elif "rural" in text and "urban" not in text:
            urban_rural_filter = "rural"
        elif "urban" in text and "rural" not in text:
            urban_rural_filter = "urban"

        ranked = find_food_deserts(scope=eff_scope, urban_rural=urban_rural_filter, limit=6)
        lines = [
            f"### Food Equity Snapshot — **{eff_scope.upper()}** (`{overview['backend']}`)",
            f"- **Active Food Deserts:** {overview['active_desert_tracts']} tracts "
            f"({overview['urban_desert_tracts']} urban, {overview['rural_frontier_desert_tracts']} rural/frontier) "
            f"affecting **{overview['population_in_deserts']:,} residents**",
            f"- **Zero-Vehicle / SNAP Households in Deserts:** {overview['zero_vehicle_households_in_deserts']:,} zero-car / "
            f"{overview['snap_households_in_deserts']:,} SNAP",
            f"- **Fragile Single-Grocer Tracts (Early Warning):** {overview['fragile_single_grocer_tracts']} tracts",
            "",
            "**Highest-Severity Tracts:**",
        ]
        for t in ranked["tracts"]:
            lines.append(
                f"- **{t['community_name']}** ({t['county_name']}, {t['state_abbr']} | `{t['tract_fips']}`, *{t['urban_rural']}*): "
                f"Severity **{t['desert_severity_score']}/100**, {t['nearest_supermarket_miles']} mi to grocer — {t['primary_barrier']}"
            )
        lines.append(
            "\n*Next step: ask me to **simulate a mobile pantry or corner-store upgrade** in any tract, "
            "check **single-grocer fragility risks**, or switch to **Resident Mode** for nearby food pantries.*"
        )
        return "\n".join(lines)

    @staticmethod
    def _detect_intervention_type(text: str) -> str:
        if any(k in text for k in ("corner", "store", "cooler", "tienda")):
            return "corner_store_upgrade"
        if any(k in text for k in ("farmer", "market", "double up")):
            return "farmers_market_snap"
        if any(k in text for k in ("cold hub", "cold chain", "warehouse", "regional hub")):
            return "community_cold_hub"
        return "mobile_pantry"

    @staticmethod
    def _extract_location(message: str) -> str | None:
        # Match 11-digit tract FIPS or 5-digit ZIP first
        m_fips = re.search(r"\b\d{11}\b", message)
        if m_fips:
            return m_fips.group(0)
        m_zip = re.search(r"\b\d{5}\b", message)
        if m_zip:
            return m_zip.group(0)

        repo = get_repository()
        low = message.lower()
        for t in repo.list_tracts(scope="us", limit=200):
            candidates = [
                t.county_name.lower(),
                *[part.strip().lower() for part in re.split(r"[/(),-]", t.community_name) if len(part.strip()) >= 4],
            ]
            for c in candidates:
                if c and c in low:
                    return t.community_name
        for r in repo.list_resources(scope="us", limit=200):
            if r.city.lower() in low:
                return r.city
        return None


_RUNTIME_SINGLETON: AgentRuntime | None = None


def get_runtime() -> AgentRuntime:
    global _RUNTIME_SINGLETON
    if _RUNTIME_SINGLETON is None:
        _RUNTIME_SINGLETON = AgentRuntime()
    return _RUNTIME_SINGLETON
