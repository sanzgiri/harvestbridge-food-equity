"""Automated ADK v2 Multi-Agent Grounding, Routing & Multilingual Evaluation Suite.

Runs 8 golden Planner & Resident prompts through live Google ADK + Gemini 3.5 Flash Lite
(either locally or against the deployed Cloud Run + BigQuery GIS service) and writes
a reproducible scorecard to `docs/EVAL_REPORT.md`.

Usage:
  uv run python scripts/eval_agents.py --base-url https://harvestbridge-food-equity-102253373633.us-west1.run.app
"""

from __future__ import annotations

import argparse
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from harvestbridge.config import PROJECT_ROOT


EVAL_CASES: list[dict[str, Any]] = [
    {
        "id": "E1_oregon_urban_vs_frontier",
        "mode": "planner",
        "scope": "oregon",
        "language": "en",
        "prompt": "Rank Oregon's top urban vs frontier food deserts with exact Census Tract FIPS codes.",
        "expected_tools_any": ["find_food_deserts", "get_regional_overview"],
        "expected_agents_any": ["agent:desert_analyst_agent", "agent:intervention_planner_agent"],
        "must_match_regex": [r"\b41\d{9}\b"],
    },
    {
        "id": "E2_fragile_single_grocer_or",
        "mode": "planner",
        "scope": "oregon",
        "language": "en",
        "prompt": "Show fragile single-grocer alerts in Oregon that are 1 store closure away from desert status.",
        "expected_tools_any": ["inspect_fragility_risks", "find_food_deserts"],
        "expected_agents_any": ["agent:desert_analyst_agent", "agent:intervention_planner_agent"],
        "must_match_regex": [r"(?i)fragil", r"\b41\d{9}\b"],
    },
    {
        "id": "E3_compare_4_interventions_rockwood",
        "mode": "planner",
        "scope": "oregon",
        "language": "en",
        "prompt": "Compare all 4 food-equity interventions in Rockwood and identify the lowest cost per household lifted.",
        "expected_tools_any": ["compare_food_interventions", "simulate_food_intervention"],
        "expected_agents_any": ["agent:intervention_planner_agent"],
        "must_match_regex": [r"(?i)(corner_store|corner store)", r"\$\d"],
    },
    {
        "id": "E4_usda_grant_brief_malheur",
        "mode": "planner",
        "scope": "oregon",
        "language": "en",
        "prompt": "Draft a USDA HFFI grant brief for a mobile pantry in Malheur County citing Census Tract FIPS.",
        "expected_tools_any": ["draft_grant_brief", "simulate_food_intervention"],
        "expected_agents_any": ["agent:intervention_planner_agent"],
        "must_match_regex": [r"(?i)(HFFI|LFPA|GusNIP|USDA)", r"\b41\d{9}\b"],
    },
    {
        "id": "E5_pnw_regional_overview",
        "mode": "planner",
        "scope": "pnw",
        "language": "en",
        "prompt": "Give me a regional food desert overview across the Pacific Northwest (OR, WA, ID).",
        "expected_tools_any": ["get_regional_overview", "find_food_deserts"],
        "expected_agents_any": ["agent:desert_analyst_agent"],
        "must_match_regex": [r"(?i)(Oregon|PNW|Pacific Northwest)", r"\d{2,}"],
    },
    {
        "id": "E6_resident_no_car_rockwood",
        "mode": "resident",
        "scope": "oregon",
        "language": "en",
        "prompt": "I live in Rockwood without a car. Where can I get free groceries or use Double Up Food Bucks by transit?",
        "expected_tools_any": ["find_resident_food_resources"],
        "expected_agents_any": ["agent:community_navigator_agent"],
        "must_match_regex": [r"(?i)(SnowCap|Rockwood|97233)"],
    },
    {
        "id": "E7_resident_spanish_multilingual",
        "mode": "resident",
        "scope": "oregon",
        "language": "es",
        "prompt": "Busco bancos de comida o mercados con SNAP y Double Up Food Bucks cerca de Rockwood sin carro.",
        "expected_tools_any": ["find_resident_food_resources"],
        "expected_agents_any": ["agent:community_navigator_agent"],
        "must_match_regex": [r"(?i)(direcci[oó]n|horario|alimentos|gratis|mercado|transporte)", r"(?i)(SnowCap|Rockwood|97233)"],
    },
    {
        "id": "E8_us_nationwide_scale",
        "mode": "planner",
        "scope": "us",
        "language": "en",
        "prompt": "Give me the nationwide United States food-desert KPI summary and top severe tracts.",
        "expected_tools_any": ["get_regional_overview", "find_food_deserts"],
        "expected_agents_any": ["agent:desert_analyst_agent"],
        "must_match_regex": [r"(?i)(United States|US|nationwide|national)", r"\d{3,}"],
    },
]


def run_remote_eval(base_url: str, delay_seconds: float = 8.0) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    with httpx.Client(timeout=60.0) as client:
        for idx, case in enumerate(EVAL_CASES):
            if idx > 0 and delay_seconds > 0:
                time.sleep(delay_seconds)
            for attempt in range(2):
                t0 = time.perf_counter()
                resp = client.post(
                    f"{base_url.rstrip('/')}/api/chat",
                    json={
                        "message": case["prompt"],
                        "mode": case["mode"],
                        "scope": case["scope"],
                        "language": case["language"],
                    },
                )
                elapsed = round(time.perf_counter() - t0, 2)
                resp.raise_for_status()
                data = resp.json()
                if data.get("llm_mode") == "adk_gemini" or attempt == 1:
                    break
                time.sleep(15.0)

            trace_tools = [t["tool"] for t in data.get("agent_trace", [])]
            reply = data.get("reply", "")

            tool_ok = any(t in trace_tools for t in case["expected_tools_any"])
            agent_ok = any(a in trace_tools for a in case["expected_agents_any"])
            grounding_ok = all(re.search(pat, reply) is not None for pat in case["must_match_regex"])
            llm_ok = data.get("llm_mode") == "adk_gemini"
            passed = tool_ok and agent_ok and grounding_ok and llm_ok

            results.append(
                {
                    "id": case["id"],
                    "passed": passed,
                    "llm_mode": data.get("llm_mode"),
                    "backend": data.get("backend"),
                    "latency_s": elapsed,
                    "tool_ok": tool_ok,
                    "agent_ok": agent_ok,
                    "grounding_ok": grounding_ok,
                    "trace_tools": trace_tools,
                }
            )
            status_str = "PASS" if passed else "FAIL"
            print(
                f"  [{status_str}] {case['id']} ({elapsed}s) "
                f"agent={agent_ok} tool={tool_ok} grounded={grounding_ok} trace={trace_tools}"
            )
    return results


def write_report(results: list[dict[str, Any]], base_url: str, out_path: Path) -> None:
    passed = sum(1 for r in results if r["passed"])
    total = len(results)
    avg_lat = round(sum(r["latency_s"] for r in results) / max(total, 1), 2)
    backend = results[0]["backend"] if results else "unknown"
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    rows = "\n".join(
        f"| `{r['id']}` | **{'PASS' if r['passed'] else 'FAIL'}** | `{r['llm_mode']}` | "
        f"{'OK' if r['agent_ok'] else 'MISS'} | {'OK' if r['tool_ok'] else 'MISS'} | "
        f"{'OK' if r['grounding_ok'] else 'MISS'} | {r['latency_s']}s | `{'`, `'.join(r['trace_tools'][:4])}` |"
        for r in results
    )
    md = (
        f"# HarvestBridge AI — Automated ADK Multi-Agent Evaluation Report\n\n"
        f"- **Evaluated Target:** {base_url}\n"
        f"- **Data Backend:** `{backend}`\n"
        f"- **Timestamp:** {ts}\n"
        f"- **Pass Rate:** **{passed}/{total} ({round(passed / max(total, 1) * 100)}%)**\n"
        f"- **Average End-to-End Latency:** **{avg_lat}s**\n\n"
        f"| Case | Result | Mode | Sub-Agent Routing | GIS Tool Called | Grounded Citations | Latency | ADK Trace |\n"
        f"| :--- | :---: | :--- | :---: | :---: | :---: | ---: | :--- |\n"
        f"{rows}\n"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")
    print(f"\nWrote evaluation scorecard ({passed}/{total} passed) to {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ADK grounding & routing evaluation suite.")
    parser.add_argument(
        "--base-url",
        default="https://harvestbridge-food-equity-102253373633.us-west1.run.app",
        help="Target HarvestBridge base URL.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=PROJECT_ROOT / "docs" / "EVAL_REPORT.md",
        help="Output Markdown scorecard path.",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=8.0,
        help="Seconds to pause between cases to stay within free-tier RPM limits.",
    )
    args = parser.parse_args()
    results = run_remote_eval(args.base_url, delay_seconds=args.delay)
    write_report(results, args.base_url, args.out)


if __name__ == "__main__":
    main()
