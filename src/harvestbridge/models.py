"""Pydantic domain models for HarvestBridge AI."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


RegionScope = Literal["oregon", "pnw", "us"]
AgentMode = Literal["planner", "resident"]
DesertStatus = Literal[
    "severe_desert",
    "moderate_desert",
    "fragile_single_grocer",
    "adequate",
]
InterventionType = Literal[
    "mobile_pantry",
    "corner_store_upgrade",
    "farmers_market_snap",
    "community_cold_hub",
]


class CensusTract(BaseModel):
    tract_fips: str
    state_abbr: str
    state_name: str
    county_name: str
    community_name: str
    region_tier: Literal["oregon", "pnw", "us_national"]
    urban_rural: Literal["urban", "rural", "frontier"]
    lat: float
    lon: float
    population: int
    households: int
    poverty_rate: float
    median_income: int
    snap_households: int
    zero_vehicle_households: int
    senior_pct: float
    is_low_income: bool
    is_food_desert_1_10: bool
    is_food_desert_half_20: bool
    nearest_supermarket_miles: float
    supermarkets_within_radius: int
    corner_stores_count: int
    snap_retailers_count: int
    transit_score: int
    climate_disruption_risk: Literal["low", "moderate", "high"]
    desert_severity_score: float
    fragility_score: float
    desert_status: DesertStatus
    primary_barrier: str
    tract_geojson: str | None = None

    @field_validator("tract_fips", mode="before")
    @classmethod
    def _coerce_fips(cls, v: Any) -> str:
        return str(v).strip().zfill(11)


class FoodResource(BaseModel):
    resource_id: str
    name: str
    resource_type: Literal[
        "food_pantry",
        "farmers_market",
        "snap_grocer",
        "corner_store_candidate",
        "supermarket",
    ]
    state_abbr: str
    county_name: str
    city: str
    zip_code: str
    address: str
    lat: float
    lon: float
    accepts_snap: bool
    accepts_wic: bool
    double_up_food_bucks: bool
    has_fresh_produce: bool
    transit_accessible: bool
    hours: str
    languages: str = "English, Spanish"
    notes: str = ""
    distance_miles: float | None = None

    @field_validator("zip_code", mode="before")
    @classmethod
    def _coerce_zip(cls, v: Any) -> str:
        return str(v).strip().zfill(5)


class InterventionSimulation(BaseModel):
    simulation_id: str
    intervention_type: InterventionType
    target_lat: float
    target_lon: float
    target_label: str
    coverage_radius_miles: float
    estimated_annual_cost_usd: int
    tracts_impacted: list[dict[str, Any]]
    total_households_reached: int
    low_income_households_lifted: int
    zero_vehicle_households_reached: int
    snap_households_reached: int
    cost_per_household_lifted_usd: float
    fragile_tracts_stabilized: int
    recommended_grant_programs: list[str]
    upgrade_candidates_nearby: list[dict[str, Any]] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str
    mode: AgentMode = "planner"
    scope: RegionScope = "oregon"
    language: str = "en"
    session_id: str | None = None


class MapAction(BaseModel):
    action_type: Literal["focus_tracts", "show_simulation", "show_comparison", "show_resources", "set_scope"]
    payload: dict[str, Any]


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    mode: AgentMode
    scope: RegionScope
    backend: str
    llm_mode: Literal["adk_gemini", "deterministic_fallback"]
    agent_trace: list[dict[str, Any]] = Field(default_factory=list)
    map_actions: list[MapAction] = Field(default_factory=list)
