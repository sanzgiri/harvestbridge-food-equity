"""FastAPI Web Server for HarvestBridge AI — Map + Dual-Mode ADK Chat UI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from harvestbridge.config import get_settings
from harvestbridge.data_layer import get_repository
from harvestbridge.models import ChatRequest, ChatResponse, InterventionType, RegionScope
from harvestbridge.runtime import get_runtime


STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="HarvestBridge AI — Food Equity & Food Desert Multi-Agent Platform",
    version="0.1.0",
    description="Google ADK v2 + Gemini + BigQuery GIS dual-mode agent for US food deserts (Oregon -> PNW -> US).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class SimulationRequest(BaseModel):
    target_query: str | None = None
    target_lat: float | None = None
    target_lon: float | None = None
    target_label: str | None = None
    intervention_type: InterventionType = "mobile_pantry"
    coverage_radius_miles: float | None = None


@app.get("/api/health")
def health() -> dict[str, Any]:
    settings = get_settings()
    repo = get_repository()
    return {
        "status": "ok",
        "backend": repo.backend_name,
        "llm_configured": settings.llm_configured,
        "gemini_model": settings.gemini_model,
        "bigquery_project": settings.effective_bq_project or None,
    }


@app.get("/api/summary")
def get_summary(scope: RegionScope = Query(default="oregon")) -> dict[str, Any]:
    repo = get_repository()
    return repo.summary_metrics(scope=scope)


@app.get("/api/tracts")
def get_tracts(
    scope: RegionScope = Query(default="oregon"),
    state: str | None = Query(default=None),
    county: str | None = Query(default=None),
    urban_rural: str | None = Query(default=None),
    status: str | None = Query(default=None),
    sort_by: str = Query(default="desert_severity_score"),
    limit: int = Query(default=100, ge=1, le=500),
    include_geometry: bool = Query(default=False),
) -> dict[str, Any]:
    repo = get_repository()
    tracts = repo.list_tracts(
        scope=scope,
        state=state,
        county=county,
        urban_rural=urban_rural,
        status=status,
        sort_by=sort_by,
        limit=limit,
        include_geometry=include_geometry,
    )
    return {
        "scope": scope,
        "backend": repo.backend_name,
        "count": len(tracts),
        "tracts": [t.model_dump() for t in tracts],
    }


@app.get("/api/resources")
def get_resources(
    scope: RegionScope = Query(default="oregon"),
    state: str | None = Query(default=None),
    city_or_county: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    snap_only: bool = Query(default=False),
    double_up_only: bool = Query(default=False),
    transit_only: bool = Query(default=False),
    fresh_produce_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    repo = get_repository()
    resources = repo.list_resources(
        scope=scope,
        state=state,
        city_or_county=city_or_county,
        resource_type=resource_type,
        snap_only=snap_only,
        double_up_only=double_up_only,
        transit_only=transit_only,
        fresh_produce_only=fresh_produce_only,
        limit=limit,
    )
    return {
        "scope": scope,
        "backend": repo.backend_name,
        "count": len(resources),
        "resources": [r.model_dump() for r in resources],
    }


@app.post("/api/simulate")
def simulate_endpoint(req: SimulationRequest) -> dict[str, Any]:
    repo = get_repository()
    lat = req.target_lat
    lon = req.target_lon
    label = req.target_label

    if lat is None or lon is None:
        if not req.target_query:
            raise HTTPException(status_code=400, detail="Provide either target_query or target_lat/target_lon.")
        tract = repo.get_tract(req.target_query.strip()) or repo.find_tract_by_query(req.target_query)
        if tract is None:
            raise HTTPException(status_code=404, detail=f"No tract found matching '{req.target_query}'.")
        lat, lon = tract.lat, tract.lon
        label = label or f"{tract.community_name} ({tract.county_name}, {tract.state_abbr})"

    sim = repo.simulate_intervention(
        intervention_type=req.intervention_type,
        target_lat=lat,
        target_lon=lon,
        target_label=label or f"Custom Site ({lat:.3f}, {lon:.3f})",
        coverage_radius_miles=req.coverage_radius_miles,
    )
    return sim.model_dump()


@app.post("/api/compare")
def compare_endpoint(req: SimulationRequest) -> dict[str, Any]:
    repo = get_repository()
    lat, lon, label = req.target_lat, req.target_lon, req.target_label
    if lat is None or lon is None:
        if not req.target_query:
            raise HTTPException(status_code=400, detail="Provide target_query or target_lat/target_lon.")
        tract = repo.get_tract(req.target_query.strip()) or repo.find_tract_by_query(req.target_query)
        if tract is None:
            raise HTTPException(status_code=404, detail=f"No tract found matching '{req.target_query}'.")
        lat, lon = tract.lat, tract.lon
        label = label or f"{tract.community_name} ({tract.county_name}, {tract.state_abbr})"
    return repo.compare_interventions(lat, lon, label or f"Site ({lat:.3f}, {lon:.3f})")


@app.post("/api/grant-brief")
def grant_brief_endpoint(req: SimulationRequest) -> dict[str, Any]:
    from harvestbridge.tools import draft_grant_brief

    query = req.target_query or ""
    if not query:
        raise HTTPException(status_code=400, detail="Provide target_query (tract FIPS or community name).")
    brief = draft_grant_brief(target_query=query, intervention_type=req.intervention_type)
    if "error" in brief:
        raise HTTPException(status_code=404, detail=brief["error"])
    safe_slug = "".join(c if c.isalnum() else "_" for c in query).strip("_").lower()[:36] or "grant_brief"
    brief["filename"] = f"harvestbridge_grant_brief_{safe_slug}_{req.intervention_type}.md"
    return brief


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest) -> ChatResponse:
    runtime = get_runtime()
    return await runtime.chat(
        message=req.message,
        mode=req.mode,
        scope=req.scope,
        language=req.language,
        session_id=req.session_id,
    )


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="UI assets not found.")
    return FileResponse(str(index_path))
