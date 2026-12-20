"""Geospatial Data Layer supporting BigQuery GIS + seamless Local SQLite mirror.

Both backends expose identical query methods and schemas so the ADK agents,
counterfactual simulator, and FastAPI UI run identically offline/locally and
on Google Cloud BigQuery + Cloud Run.
"""

from __future__ import annotations

import json
import math
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from harvestbridge.config import Settings, get_settings
from harvestbridge.models import (
    CensusTract,
    FoodResource,
    InterventionSimulation,
    InterventionType,
    RegionScope,
)
from harvestbridge.seed_data import SEED_RESOURCES, SEED_TRACTS


PNW_STATES = ("OR", "WA", "ID")
EARTH_RADIUS_MILES = 3958.7613

INTERVENTION_PROFILES: dict[InterventionType, dict[str, Any]] = {
    "mobile_pantry": {
        "default_radius_urban": 2.0,
        "default_radius_rural": 15.0,
        "annual_cost_usd": 95000,
        "lift_factor": 0.62,
        "grants": [
            "USDA Local Food Purchase Assistance (LFPA)",
            "Oregon Food Bank Regional Capacity Grant",
            "USDA Healthy Food Financing Initiative (HFFI)",
        ],
    },
    "corner_store_upgrade": {
        "default_radius_urban": 1.25,
        "default_radius_rural": 8.0,
        "annual_cost_usd": 42000,
        "lift_factor": 0.48,
        "grants": [
            "USDA Healthy Food Financing Initiative (HFFI) — Small Retail",
            "USDA GusNIP / Double Up Food Bucks Expansion",
            "State Healthy Corner Store Cold-Chain Rebate",
        ],
    },
    "farmers_market_snap": {
        "default_radius_urban": 1.75,
        "default_radius_rural": 12.0,
        "annual_cost_usd": 58000,
        "lift_factor": 0.54,
        "grants": [
            "USDA GusNIP Nutrition Incentive Grant (Double Up Food Bucks)",
            "USDA Farmers Market Promotion Program (FMPP)",
            "WIC Farmers Market Nutrition Program (FMNP)",
        ],
    },
    "community_cold_hub": {
        "default_radius_urban": 3.0,
        "default_radius_rural": 25.0,
        "annual_cost_usd": 145000,
        "lift_factor": 0.78,
        "grants": [
            "USDA Regional Food System Partnerships (RFSP)",
            "USDA ReConnect / Rural Community Development Initiative",
            "USDA Healthy Food Financing Initiative (HFFI) — Infrastructure",
        ],
    },
}


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in statute miles."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def scope_states(scope: RegionScope) -> tuple[str, ...] | None:
    if scope == "oregon":
        return ("OR",)
    if scope == "pnw":
        return PNW_STATES
    return None


class LocalSQLiteRepository:
    """Offline/local SQLite geospatial repository mirroring BigQuery GIS tables."""

    backend_name = "local_sqlite"

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema_and_seed()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema_and_seed(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS census_food_deserts (
                    tract_fips TEXT PRIMARY KEY,
                    state_abbr TEXT NOT NULL,
                    state_name TEXT NOT NULL,
                    county_name TEXT NOT NULL,
                    community_name TEXT NOT NULL,
                    region_tier TEXT NOT NULL,
                    urban_rural TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    population INTEGER NOT NULL,
                    households INTEGER NOT NULL,
                    poverty_rate REAL NOT NULL,
                    median_income INTEGER NOT NULL,
                    snap_households INTEGER NOT NULL,
                    zero_vehicle_households INTEGER NOT NULL,
                    senior_pct REAL NOT NULL,
                    is_low_income INTEGER NOT NULL,
                    is_food_desert_1_10 INTEGER NOT NULL,
                    is_food_desert_half_20 INTEGER NOT NULL,
                    nearest_supermarket_miles REAL NOT NULL,
                    supermarkets_within_radius INTEGER NOT NULL,
                    corner_stores_count INTEGER NOT NULL,
                    snap_retailers_count INTEGER NOT NULL,
                    transit_score INTEGER NOT NULL,
                    climate_disruption_risk TEXT NOT NULL,
                    desert_severity_score REAL NOT NULL,
                    fragility_score REAL NOT NULL,
                    desert_status TEXT NOT NULL,
                    primary_barrier TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS food_resources (
                    resource_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    state_abbr TEXT NOT NULL,
                    county_name TEXT NOT NULL,
                    city TEXT NOT NULL,
                    zip_code TEXT NOT NULL,
                    address TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    accepts_snap INTEGER NOT NULL,
                    accepts_wic INTEGER NOT NULL,
                    double_up_food_bucks INTEGER NOT NULL,
                    has_fresh_produce INTEGER NOT NULL,
                    transit_accessible INTEGER NOT NULL,
                    hours TEXT NOT NULL,
                    languages TEXT NOT NULL,
                    notes TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS interventions_log (
                    simulation_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    intervention_type TEXT NOT NULL,
                    target_label TEXT NOT NULL,
                    target_lat REAL NOT NULL,
                    target_lon REAL NOT NULL,
                    coverage_radius_miles REAL NOT NULL,
                    estimated_annual_cost_usd INTEGER NOT NULL,
                    low_income_households_lifted INTEGER NOT NULL,
                    zero_vehicle_households_reached INTEGER NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_tracts_state_severity
                    ON census_food_deserts (state_abbr, desert_severity_score DESC);
                CREATE INDEX IF NOT EXISTS idx_tracts_state_status
                    ON census_food_deserts (state_abbr, desert_status);
                CREATE INDEX IF NOT EXISTS idx_tracts_lat_lon
                    ON census_food_deserts (lat, lon);
                CREATE INDEX IF NOT EXISTS idx_resources_state_type
                    ON food_resources (state_abbr, resource_type);
                """
            )
            tract_count = conn.execute("SELECT COUNT(*) FROM census_food_deserts").fetchone()[0]
            if tract_count == 0:
                self.upsert_tracts(SEED_TRACTS, conn=conn)
            res_count = conn.execute("SELECT COUNT(*) FROM food_resources").fetchone()[0]
            if res_count == 0:
                self.upsert_resources(SEED_RESOURCES, conn=conn)

    def upsert_tracts(self, tracts: list[dict[str, Any]], conn: sqlite3.Connection | None = None) -> int:
        own_conn = conn is None
        if own_conn:
            conn = self._connect()
        try:
            sql = """
                INSERT OR REPLACE INTO census_food_deserts (
                    tract_fips, state_abbr, state_name, county_name, community_name,
                    region_tier, urban_rural, lat, lon, population, households,
                    poverty_rate, median_income, snap_households, zero_vehicle_households,
                    senior_pct, is_low_income, is_food_desert_1_10, is_food_desert_half_20,
                    nearest_supermarket_miles, supermarkets_within_radius,
                    corner_stores_count, snap_retailers_count, transit_score,
                    climate_disruption_risk, desert_severity_score, fragility_score,
                    desert_status, primary_barrier
                ) VALUES (
                    :tract_fips, :state_abbr, :state_name, :county_name, :community_name,
                    :region_tier, :urban_rural, :lat, :lon, :population, :households,
                    :poverty_rate, :median_income, :snap_households, :zero_vehicle_households,
                    :senior_pct, :is_low_income, :is_food_desert_1_10, :is_food_desert_half_20,
                    :nearest_supermarket_miles, :supermarkets_within_radius,
                    :corner_stores_count, :snap_retailers_count, :transit_score,
                    :climate_disruption_risk, :desert_severity_score, :fragility_score,
                    :desert_status, :primary_barrier
                )
            """
            rows = []
            for t in tracts:
                r = dict(t)
                r["is_low_income"] = int(bool(r["is_low_income"]))
                r["is_food_desert_1_10"] = int(bool(r["is_food_desert_1_10"]))
                r["is_food_desert_half_20"] = int(bool(r["is_food_desert_half_20"]))
                rows.append(r)
            conn.executemany(sql, rows)
            conn.commit()
            return len(rows)
        finally:
            if own_conn:
                conn.close()

    def upsert_resources(self, resources: list[dict[str, Any]], conn: sqlite3.Connection | None = None) -> int:
        own_conn = conn is None
        if own_conn:
            conn = self._connect()
        try:
            sql = """
                INSERT OR REPLACE INTO food_resources (
                    resource_id, name, resource_type, state_abbr, county_name, city,
                    zip_code, address, lat, lon, accepts_snap, accepts_wic,
                    double_up_food_bucks, has_fresh_produce, transit_accessible,
                    hours, languages, notes
                ) VALUES (
                    :resource_id, :name, :resource_type, :state_abbr, :county_name, :city,
                    :zip_code, :address, :lat, :lon, :accepts_snap, :accepts_wic,
                    :double_up_food_bucks, :has_fresh_produce, :transit_accessible,
                    :hours, :languages, :notes
                )
            """
            rows = []
            for res in resources:
                r = dict(res)
                for b in (
                    "accepts_snap",
                    "accepts_wic",
                    "double_up_food_bucks",
                    "has_fresh_produce",
                    "transit_accessible",
                ):
                    r[b] = int(bool(r[b]))
                rows.append(r)
            conn.executemany(sql, rows)
            conn.commit()
            return len(rows)
        finally:
            if own_conn:
                conn.close()

    def list_tracts(
        self,
        scope: RegionScope = "oregon",
        state: str | None = None,
        county: str | None = None,
        urban_rural: str | None = None,
        status: str | None = None,
        sort_by: str = "desert_severity_score",
        limit: int = 100,
        include_geometry: bool = False,
    ) -> list[CensusTract]:
        clauses: list[str] = []
        params: list[Any] = []

        if state:
            clauses.append("UPPER(state_abbr) = ?")
            params.append(state.upper())
        else:
            states = scope_states(scope)
            if states:
                placeholders = ",".join("?" for _ in states)
                clauses.append(f"state_abbr IN ({placeholders})")
                params.extend(states)

        if county:
            clauses.append("LOWER(county_name) LIKE ?")
            params.append(f"%{county.lower()}%")

        if urban_rural:
            clauses.append("LOWER(urban_rural) = ?")
            params.append(urban_rural.lower())

        if status:
            if status.lower() == "priority":
                clauses.append("desert_status IN ('severe_desert', 'moderate_desert', 'fragile_single_grocer')")
            else:
                clauses.append("LOWER(desert_status) = ?")
                params.append(status.lower())

        allowed_sorts = {
            "desert_severity_score": "desert_severity_score DESC",
            "fragility_score": "fragility_score DESC",
            "zero_vehicle_households": "zero_vehicle_households DESC",
            "snap_households": "snap_households DESC",
            "nearest_supermarket_miles": "nearest_supermarket_miles DESC",
            "poverty_rate": "poverty_rate DESC",
        }
        order_clause = allowed_sorts.get(sort_by, "desert_severity_score DESC")
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM census_food_deserts {where_sql} ORDER BY {order_clause} LIMIT ?",
                [*params, limit],
            ).fetchall()

        return [CensusTract(**dict(r)) for r in rows]

    def get_tract(self, tract_fips: str) -> CensusTract | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM census_food_deserts WHERE tract_fips = ?",
                (tract_fips,),
            ).fetchone()
        return CensusTract(**dict(row)) if row else None

    def find_tract_by_query(self, query: str) -> CensusTract | None:
        q = query.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM census_food_deserts
                WHERE LOWER(tract_fips) = ?
                   OR LOWER(community_name) LIKE ?
                   OR LOWER(county_name) LIKE ?
                   OR LOWER(state_name) LIKE ?
                ORDER BY desert_severity_score DESC
                LIMIT 1
                """,
                (q, f"%{q}%", f"%{q}%", f"%{q}%"),
            ).fetchone()
            if row:
                return CensusTract(**dict(row))
            for tok in [t for t in q.replace(",", " ").split() if len(t) >= 4]:
                row = conn.execute(
                    """
                    SELECT * FROM census_food_deserts
                    WHERE LOWER(community_name) LIKE ?
                       OR LOWER(county_name) LIKE ?
                       OR LOWER(state_name) LIKE ?
                    ORDER BY desert_severity_score DESC
                    LIMIT 1
                    """,
                    (f"%{tok}%", f"%{tok}%", f"%{tok}%"),
                ).fetchone()
                if row:
                    return CensusTract(**dict(row))
        return None

    def list_resources(
        self,
        scope: RegionScope = "us",
        state: str | None = None,
        city_or_county: str | None = None,
        resource_type: str | None = None,
        snap_only: bool = False,
        double_up_only: bool = False,
        transit_only: bool = False,
        fresh_produce_only: bool = False,
        near_lat: float | None = None,
        near_lon: float | None = None,
        max_miles: float | None = None,
        limit: int = 50,
    ) -> list[FoodResource]:
        clauses: list[str] = []
        params: list[Any] = []

        if state:
            clauses.append("UPPER(state_abbr) = ?")
            params.append(state.upper())
        elif near_lat is None:
            states = scope_states(scope)
            if states:
                placeholders = ",".join("?" for _ in states)
                clauses.append(f"state_abbr IN ({placeholders})")
                params.extend(states)

        if city_or_county:
            pat = f"%{city_or_county.lower()}%"
            clauses.append("(LOWER(city) LIKE ? OR LOWER(county_name) LIKE ? OR zip_code LIKE ? OR LOWER(name) LIKE ?)")
            params.extend([pat, pat, pat, pat])

        if resource_type:
            clauses.append("resource_type = ?")
            params.append(resource_type)
        if snap_only:
            clauses.append("accepts_snap = 1")
        if double_up_only:
            clauses.append("double_up_food_bucks = 1")
        if transit_only:
            clauses.append("transit_accessible = 1")
        if fresh_produce_only:
            clauses.append("has_fresh_produce = 1")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(f"SELECT * FROM food_resources {where_sql}", params).fetchall()

        results: list[FoodResource] = []
        for r in rows:
            d = dict(r)
            if near_lat is not None and near_lon is not None:
                dist = round(haversine_miles(near_lat, near_lon, d["lat"], d["lon"]), 2)
                if max_miles is not None and dist > max_miles:
                    continue
                d["distance_miles"] = dist
            results.append(FoodResource(**d))

        if near_lat is not None and near_lon is not None:
            results.sort(key=lambda x: x.distance_miles if x.distance_miles is not None else 9999.0)
        return results[:limit]

    def summary_metrics(self, scope: RegionScope = "oregon") -> dict[str, Any]:
        states = scope_states(scope)
        where_sql = ""
        params: list[Any] = []
        if states:
            placeholders = ",".join("?" for _ in states)
            where_sql = f"WHERE state_abbr IN ({placeholders})"
            params = list(states)

        with self._connect() as conn:
            t_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_tracts,
                    SUM(CASE WHEN desert_status IN ('severe_desert', 'moderate_desert') THEN 1 ELSE 0 END) AS active_deserts,
                    SUM(CASE WHEN desert_status = 'severe_desert' THEN 1 ELSE 0 END) AS severe_deserts,
                    SUM(CASE WHEN desert_status = 'fragile_single_grocer' THEN 1 ELSE 0 END) AS fragile_tracts,
                    SUM(CASE WHEN desert_status IN ('severe_desert', 'moderate_desert') AND urban_rural = 'urban' THEN 1 ELSE 0 END) AS urban_deserts,
                    SUM(CASE WHEN desert_status IN ('severe_desert', 'moderate_desert') AND urban_rural IN ('rural', 'frontier') THEN 1 ELSE 0 END) AS rural_deserts,
                    SUM(CASE WHEN desert_status IN ('severe_desert', 'moderate_desert') THEN population ELSE 0 END) AS pop_deserts,
                    SUM(CASE WHEN desert_status IN ('severe_desert', 'moderate_desert') THEN snap_households ELSE 0 END) AS snap_deserts,
                    SUM(CASE WHEN desert_status IN ('severe_desert', 'moderate_desert') THEN zero_vehicle_households ELSE 0 END) AS zv_deserts,
                    ROUND(AVG(desert_severity_score), 1) AS avg_sev
                FROM census_food_deserts
                {where_sql}
                """,
                params,
            ).fetchone()
            r_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_res,
                    SUM(CASE WHEN double_up_food_bucks = 1 THEN 1 ELSE 0 END) AS dufb_cnt,
                    SUM(CASE WHEN resource_type = 'corner_store_candidate' THEN 1 ELSE 0 END) AS cand_cnt
                FROM food_resources
                {where_sql}
                """,
                params,
            ).fetchone()

        return {
            "scope": scope,
            "backend": self.backend_name,
            "total_tracts_monitored": int(t_row["total_tracts"] or 0),
            "active_desert_tracts": int(t_row["active_deserts"] or 0),
            "severe_desert_tracts": int(t_row["severe_deserts"] or 0),
            "fragile_single_grocer_tracts": int(t_row["fragile_tracts"] or 0),
            "urban_desert_tracts": int(t_row["urban_deserts"] or 0),
            "rural_frontier_desert_tracts": int(t_row["rural_deserts"] or 0),
            "population_in_deserts": int(t_row["pop_deserts"] or 0),
            "snap_households_in_deserts": int(t_row["snap_deserts"] or 0),
            "zero_vehicle_households_in_deserts": int(t_row["zv_deserts"] or 0),
            "avg_severity_score": float(t_row["avg_sev"] or 0.0),
            "total_resources": int(r_row["total_res"] or 0),
            "double_up_markets": int(r_row["dufb_cnt"] or 0),
            "corner_store_upgrade_candidates": int(r_row["cand_cnt"] or 0),
        }

    def simulate_intervention(
        self,
        intervention_type: InterventionType,
        target_lat: float,
        target_lon: float,
        target_label: str,
        coverage_radius_miles: float | None = None,
    ) -> InterventionSimulation:
        """Run a counterfactual geospatial simulation measuring households lifted out of desert status."""
        profile = INTERVENTION_PROFILES[intervention_type]
        # Fast bounding-box query in SQLite (~35 mile search window) so 72k+ tracts run in <10ms
        lat_pad = 0.65
        lon_pad = 0.95
        with self._connect() as conn:
            bbox_rows = conn.execute(
                """
                SELECT * FROM census_food_deserts
                WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?
                """,
                (target_lat - lat_pad, target_lat + lat_pad, target_lon - lon_pad, target_lon + lon_pad),
            ).fetchall()
        nearby_tracts = [CensusTract(**dict(r)) for r in bbox_rows] or self.list_tracts(scope="us", limit=500)

        nearest_tract = min(
            nearby_tracts,
            key=lambda t: haversine_miles(target_lat, target_lon, t.lat, t.lon),
        )
        is_rural = nearest_tract.urban_rural in ("rural", "frontier")
        radius = coverage_radius_miles or (
            profile["default_radius_rural"] if is_rural else profile["default_radius_urban"]
        )
        all_tracts = nearby_tracts

        impacted: list[dict[str, Any]] = []
        total_hh = 0
        lifted_li_hh = 0
        zero_veh = 0
        snap_hh = 0
        fragile_stabilized = 0

        for t in all_tracts:
            d = haversine_miles(target_lat, target_lon, t.lat, t.lon)
            if d <= radius:
                decay = max(0.35, 1.0 - (d / max(radius * 1.4, 0.5)))
                li_hh_est = int(t.households * (t.poverty_rate / 100.0))
                lifted = int(round(li_hh_est * profile["lift_factor"] * decay))
                zv_reached = int(round(t.zero_vehicle_households * profile["lift_factor"] * decay))
                snap_reached = int(round(t.snap_households * profile["lift_factor"] * decay))

                total_hh += t.households
                lifted_li_hh += lifted
                zero_veh += zv_reached
                snap_hh += snap_reached
                if t.desert_status == "fragile_single_grocer":
                    fragile_stabilized += 1

                impacted.append(
                    {
                        "tract_fips": t.tract_fips,
                        "community_name": t.community_name,
                        "county_name": t.county_name,
                        "state_abbr": t.state_abbr,
                        "urban_rural": t.urban_rural,
                        "distance_miles": round(d, 2),
                        "current_status": t.desert_status,
                        "severity_before": t.desert_severity_score,
                        "severity_after": round(max(12.0, t.desert_severity_score * (1.0 - 0.42 * decay)), 1),
                        "low_income_households_lifted": lifted,
                        "zero_vehicle_households_reached": zv_reached,
                    }
                )

        # Ensure at least the nearest tract is modeled if user picked a spot slightly outside centroid
        if not impacted:
            d = haversine_miles(target_lat, target_lon, nearest_tract.lat, nearest_tract.lon)
            li_hh_est = int(nearest_tract.households * (nearest_tract.poverty_rate / 100.0))
            lifted = int(round(li_hh_est * profile["lift_factor"] * 0.65))
            zv_reached = int(round(nearest_tract.zero_vehicle_households * profile["lift_factor"] * 0.65))
            snap_reached = int(round(nearest_tract.snap_households * profile["lift_factor"] * 0.65))
            total_hh = nearest_tract.households
            lifted_li_hh = lifted
            zero_veh = zv_reached
            snap_hh = snap_reached
            if nearest_tract.desert_status == "fragile_single_grocer":
                fragile_stabilized = 1
            impacted.append(
                {
                    "tract_fips": nearest_tract.tract_fips,
                    "community_name": nearest_tract.community_name,
                    "county_name": nearest_tract.county_name,
                    "state_abbr": nearest_tract.state_abbr,
                    "urban_rural": nearest_tract.urban_rural,
                    "distance_miles": round(d, 2),
                    "current_status": nearest_tract.desert_status,
                    "severity_before": nearest_tract.desert_severity_score,
                    "severity_after": round(max(15.0, nearest_tract.desert_severity_score * 0.68), 1),
                    "low_income_households_lifted": lifted,
                    "zero_vehicle_households_reached": zv_reached,
                }
            )

        cost = int(profile["annual_cost_usd"])
        cost_per_hh = round(cost / max(lifted_li_hh, 1), 2)

        upgrade_candidates = [
            r.model_dump()
            for r in self.list_resources(
                resource_type="corner_store_candidate",
                near_lat=target_lat,
                near_lon=target_lon,
                max_miles=max(radius * 1.5, 5.0),
                limit=5,
            )
        ]

        sim = InterventionSimulation(
            simulation_id=f"sim-{uuid.uuid4().hex[:8]}",
            intervention_type=intervention_type,
            target_lat=target_lat,
            target_lon=target_lon,
            target_label=target_label,
            coverage_radius_miles=round(radius, 2),
            estimated_annual_cost_usd=cost,
            tracts_impacted=impacted,
            total_households_reached=total_hh,
            low_income_households_lifted=lifted_li_hh,
            zero_vehicle_households_reached=zero_veh,
            snap_households_reached=snap_hh,
            cost_per_household_lifted_usd=cost_per_hh,
            fragile_tracts_stabilized=fragile_stabilized,
            recommended_grant_programs=list(profile["grants"]),
            upgrade_candidates_nearby=upgrade_candidates,
        )
        self._log_simulation(sim)
        return sim

    def compare_interventions(
        self,
        target_lat: float,
        target_lon: float,
        target_label: str,
    ) -> dict[str, Any]:
        sims = [
            self.simulate_intervention(itype, target_lat, target_lon, target_label)
            for itype in ("corner_store_upgrade", "farmers_market_snap", "mobile_pantry", "community_cold_hub")
        ]
        by_cost = sorted(sims, key=lambda s: s.cost_per_household_lifted_usd)
        by_reach = sorted(sims, key=lambda s: s.low_income_households_lifted, reverse=True)
        return {
            "target_label": target_label,
            "target_lat": target_lat,
            "target_lon": target_lon,
            "best_cost_efficiency": by_cost[0].intervention_type,
            "highest_total_reach": by_reach[0].intervention_type,
            "comparisons": [s.model_dump() for s in by_cost],
        }

    def _log_simulation(self, sim: InterventionSimulation) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO interventions_log (
                    simulation_id, created_at, intervention_type, target_label,
                    target_lat, target_lon, coverage_radius_miles,
                    estimated_annual_cost_usd, low_income_households_lifted,
                    zero_vehicle_households_reached, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sim.simulation_id,
                    datetime.now(timezone.utc).isoformat(),
                    sim.intervention_type,
                    sim.target_label,
                    sim.target_lat,
                    sim.target_lon,
                    sim.coverage_radius_miles,
                    sim.estimated_annual_cost_usd,
                    sim.low_income_households_lifted,
                    sim.zero_vehicle_households_reached,
                    sim.model_dump_json(),
                ),
            )
            conn.commit()


class BigQueryGISRepository:
    """Google Cloud BigQuery GIS repository using ST_GEOGPOINT / ST_DWITHIN."""

    backend_name = "bigquery_gis"

    def __init__(self, project_id: str, dataset_id: str):
        from google.cloud import bigquery

        self.project_id = project_id
        self.dataset_id = dataset_id
        self.client = bigquery.Client(project=project_id)
        self.tracts_table = f"`{project_id}.{dataset_id}.census_food_deserts`"
        self.boundaries_table = f"`{project_id}.{dataset_id}.tract_boundaries`"
        self.resources_table = f"`{project_id}.{dataset_id}.food_resources`"
        self.log_table = f"`{project_id}.{dataset_id}.interventions_log`"
        # Quick probe so auto-mode gracefully falls back if dataset isn't loaded yet
        self.client.get_table(f"{project_id}.{dataset_id}.census_food_deserts")

    def list_tracts(
        self,
        scope: RegionScope = "oregon",
        state: str | None = None,
        county: str | None = None,
        urban_rural: str | None = None,
        status: str | None = None,
        sort_by: str = "desert_severity_score",
        limit: int = 100,
        include_geometry: bool = False,
    ) -> list[CensusTract]:
        from google.cloud import bigquery

        clauses: list[str] = []
        params: list[Any] = []

        if state:
            clauses.append("UPPER(t.state_abbr) = @state")
            params.append(bigquery.ScalarQueryParameter("state", "STRING", state.upper()))
        else:
            states = scope_states(scope)
            if states:
                clauses.append("t.state_abbr IN UNNEST(@states)")
                params.append(bigquery.ArrayQueryParameter("states", "STRING", list(states)))

        if county:
            clauses.append("LOWER(t.county_name) LIKE @county")
            params.append(bigquery.ScalarQueryParameter("county", "STRING", f"%{county.lower()}%"))

        if urban_rural:
            clauses.append("LOWER(t.urban_rural) = @urban_rural")
            params.append(bigquery.ScalarQueryParameter("urban_rural", "STRING", urban_rural.lower()))

        if status:
            if status.lower() == "priority":
                clauses.append("t.desert_status IN ('severe_desert', 'moderate_desert', 'fragile_single_grocer')")
            else:
                clauses.append("LOWER(t.desert_status) = @status")
                params.append(bigquery.ScalarQueryParameter("status", "STRING", status.lower()))

        allowed_sorts = {
            "desert_severity_score": "t.desert_severity_score DESC",
            "fragility_score": "t.fragility_score DESC",
            "zero_vehicle_households": "t.zero_vehicle_households DESC",
            "snap_households": "t.snap_households DESC",
            "nearest_supermarket_miles": "t.nearest_supermarket_miles DESC",
            "poverty_rate": "t.poverty_rate DESC",
        }
        order_clause = allowed_sorts.get(sort_by, "t.desert_severity_score DESC")
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        if include_geometry:
            sql = f"""
                SELECT t.* EXCEPT(geom), b.tract_geojson
                FROM {self.tracts_table} t
                LEFT JOIN {self.boundaries_table} b USING (tract_fips)
                {where_sql}
                ORDER BY {order_clause}
                LIMIT @limit
            """
        else:
            sql = f"""
                SELECT t.* EXCEPT(geom)
                FROM {self.tracts_table} t
                {where_sql}
                ORDER BY {order_clause}
                LIMIT @limit
            """
        params.append(bigquery.ScalarQueryParameter("limit", "INT64", limit))
        job_config = bigquery.QueryJobConfig(query_parameters=params)
        rows = self.client.query(sql, job_config=job_config).result()
        return [CensusTract(**dict(r)) for r in rows]

    def get_tract(self, tract_fips: str) -> CensusTract | None:
        from google.cloud import bigquery

        sql = f"SELECT * EXCEPT(geom) FROM {self.tracts_table} WHERE tract_fips = @fips LIMIT 1"
        cfg = bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("fips", "STRING", tract_fips)]
        )
        rows = list(self.client.query(sql, job_config=cfg).result())
        return CensusTract(**dict(rows[0])) if rows else None

    def find_tract_by_query(self, query: str) -> CensusTract | None:
        from google.cloud import bigquery

        q = f"%{query.strip().lower()}%"
        sql = f"""
            SELECT * EXCEPT(geom)
            FROM {self.tracts_table}
            WHERE LOWER(community_name) LIKE @q
               OR LOWER(county_name) LIKE @q
               OR LOWER(state_name) LIKE @q
               OR tract_fips LIKE @q
            ORDER BY desert_severity_score DESC
            LIMIT 1
        """
        cfg = bigquery.QueryJobConfig(query_parameters=[bigquery.ScalarQueryParameter("q", "STRING", q)])
        rows = list(self.client.query(sql, job_config=cfg).result())
        return CensusTract(**dict(rows[0])) if rows else None

    def list_resources(
        self,
        scope: RegionScope = "us",
        state: str | None = None,
        city_or_county: str | None = None,
        resource_type: str | None = None,
        snap_only: bool = False,
        double_up_only: bool = False,
        transit_only: bool = False,
        fresh_produce_only: bool = False,
        near_lat: float | None = None,
        near_lon: float | None = None,
        max_miles: float | None = None,
        limit: int = 50,
    ) -> list[FoodResource]:
        from google.cloud import bigquery

        clauses: list[str] = []
        params: list[Any] = []
        select_extra = "NULL AS distance_miles"
        order_sql = (
            "ORDER BY CASE resource_type "
            "WHEN 'food_pantry' THEN 1 "
            "WHEN 'farmers_market' THEN 2 "
            "WHEN 'snap_grocer' THEN 3 "
            "WHEN 'supermarket' THEN 4 "
            "ELSE 5 END, double_up_food_bucks DESC, name ASC"
        )

        if near_lat is not None and near_lon is not None:
            select_extra = (
                "ROUND(ST_DISTANCE(geom, ST_GEOGPOINT(@near_lon, @near_lat)) / 1609.344, 2) AS distance_miles"
            )
            params.append(bigquery.ScalarQueryParameter("near_lat", "FLOAT64", near_lat))
            params.append(bigquery.ScalarQueryParameter("near_lon", "FLOAT64", near_lon))
            if max_miles is not None:
                clauses.append("ST_DWITHIN(geom, ST_GEOGPOINT(@near_lon, @near_lat), @max_meters)")
                params.append(bigquery.ScalarQueryParameter("max_meters", "FLOAT64", max_miles * 1609.344))
            order_sql = "ORDER BY distance_miles ASC"

        if state:
            clauses.append("UPPER(state_abbr) = @state")
            params.append(bigquery.ScalarQueryParameter("state", "STRING", state.upper()))
        elif near_lat is None:
            states = scope_states(scope)
            if states:
                clauses.append("state_abbr IN UNNEST(@states)")
                params.append(bigquery.ArrayQueryParameter("states", "STRING", list(states)))

        if city_or_county:
            clauses.append(
                "(LOWER(city) LIKE @q OR LOWER(county_name) LIKE @q OR zip_code LIKE @q OR LOWER(name) LIKE @q)"
            )
            params.append(bigquery.ScalarQueryParameter("q", "STRING", f"%{city_or_county.lower()}%"))

        if resource_type:
            clauses.append("resource_type = @rtype")
            params.append(bigquery.ScalarQueryParameter("rtype", "STRING", resource_type))
        if snap_only:
            clauses.append("accepts_snap = TRUE")
        if double_up_only:
            clauses.append("double_up_food_bucks = TRUE")
        if transit_only:
            clauses.append("transit_accessible = TRUE")
        if fresh_produce_only:
            clauses.append("has_fresh_produce = TRUE")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT * EXCEPT(geom), {select_extra}
            FROM {self.resources_table}
            {where_sql}
            {order_sql}
            LIMIT @limit
        """
        params.append(bigquery.ScalarQueryParameter("limit", "INT64", limit))
        rows = self.client.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=params)).result()
        return [FoodResource(**dict(r)) for r in rows]

    def summary_metrics(self, scope: RegionScope = "oregon") -> dict[str, Any]:
        from google.cloud import bigquery

        states = scope_states(scope)
        where_sql = ""
        params: list[Any] = []
        if states:
            where_sql = "WHERE state_abbr IN UNNEST(@states)"
            params.append(bigquery.ArrayQueryParameter("states", "STRING", list(states)))
        cfg = bigquery.QueryJobConfig(query_parameters=params)

        t_row = dict(
            list(
                self.client.query(
                    f"""
                    SELECT
                        COUNT(*) AS total_tracts,
                        COUNTIF(desert_status IN ('severe_desert', 'moderate_desert')) AS active_deserts,
                        COUNTIF(desert_status = 'severe_desert') AS severe_deserts,
                        COUNTIF(desert_status = 'fragile_single_grocer') AS fragile_tracts,
                        COUNTIF(desert_status IN ('severe_desert', 'moderate_desert') AND urban_rural = 'urban') AS urban_deserts,
                        COUNTIF(desert_status IN ('severe_desert', 'moderate_desert') AND urban_rural IN ('rural', 'frontier')) AS rural_deserts,
                        SUM(IF(desert_status IN ('severe_desert', 'moderate_desert'), population, 0)) AS pop_deserts,
                        SUM(IF(desert_status IN ('severe_desert', 'moderate_desert'), snap_households, 0)) AS snap_deserts,
                        SUM(IF(desert_status IN ('severe_desert', 'moderate_desert'), zero_vehicle_households, 0)) AS zv_deserts,
                        ROUND(AVG(desert_severity_score), 1) AS avg_sev
                    FROM {self.tracts_table}
                    {where_sql}
                    """,
                    job_config=cfg,
                ).result()
            )[0]
        )
        r_row = dict(
            list(
                self.client.query(
                    f"""
                    SELECT
                        COUNT(*) AS total_res,
                        COUNTIF(double_up_food_bucks) AS dufb_cnt,
                        COUNTIF(resource_type = 'corner_store_candidate') AS cand_cnt
                    FROM {self.resources_table}
                    {where_sql}
                    """,
                    job_config=cfg,
                ).result()
            )[0]
        )
        return {
            "scope": scope,
            "backend": self.backend_name,
            "total_tracts_monitored": int(t_row["total_tracts"] or 0),
            "active_desert_tracts": int(t_row["active_deserts"] or 0),
            "severe_desert_tracts": int(t_row["severe_deserts"] or 0),
            "fragile_single_grocer_tracts": int(t_row["fragile_tracts"] or 0),
            "urban_desert_tracts": int(t_row["urban_deserts"] or 0),
            "rural_frontier_desert_tracts": int(t_row["rural_deserts"] or 0),
            "population_in_deserts": int(t_row["pop_deserts"] or 0),
            "snap_households_in_deserts": int(t_row["snap_deserts"] or 0),
            "zero_vehicle_households_in_deserts": int(t_row["zv_deserts"] or 0),
            "avg_severity_score": float(t_row["avg_sev"] or 0.0),
            "total_resources": int(r_row["total_res"] or 0),
            "double_up_markets": int(r_row["dufb_cnt"] or 0),
            "corner_store_upgrade_candidates": int(r_row["cand_cnt"] or 0),
        }

    def simulate_intervention(
        self,
        intervention_type: InterventionType,
        target_lat: float,
        target_lon: float,
        target_label: str,
        coverage_radius_miles: float | None = None,
    ) -> InterventionSimulation:
        """Run counterfactual GIS simulation using BigQuery ST_DWITHIN & ST_DISTANCE."""
        from google.cloud import bigquery

        profile = INTERVENTION_PROFILES[intervention_type]
        if coverage_radius_miles is not None:
            radius = coverage_radius_miles
        else:
            # Calibrate default urban vs rural/frontier radius from nearest tract
            probe_sql = f"""
                SELECT urban_rural
                FROM {self.tracts_table}
                ORDER BY ST_DISTANCE(geom, ST_GEOGPOINT(@lon, @lat)) ASC
                LIMIT 1
            """
            probe_cfg = bigquery.QueryJobConfig(
                query_parameters=[
                    bigquery.ScalarQueryParameter("lat", "FLOAT64", target_lat),
                    bigquery.ScalarQueryParameter("lon", "FLOAT64", target_lon),
                ]
            )
            probe_rows = list(self.client.query(probe_sql, job_config=probe_cfg).result())
            is_rural = bool(probe_rows and probe_rows[0]["urban_rural"] in ("rural", "frontier"))
            radius = profile["default_radius_rural"] if is_rural else profile["default_radius_urban"]
        sql = f"""
            SELECT * EXCEPT(geom),
                   ROUND(ST_DISTANCE(geom, ST_GEOGPOINT(@lon, @lat)) / 1609.344, 2) AS dist_miles
            FROM {self.tracts_table}
            WHERE ST_DWITHIN(geom, ST_GEOGPOINT(@lon, @lat), @meters)
            ORDER BY dist_miles ASC
        """
        cfg = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("lat", "FLOAT64", target_lat),
                bigquery.ScalarQueryParameter("lon", "FLOAT64", target_lon),
                bigquery.ScalarQueryParameter("meters", "FLOAT64", radius * 1609.344),
            ]
        )
        rows = [dict(r) for r in self.client.query(sql, job_config=cfg).result()]
        impacted: list[dict[str, Any]] = []
        total_hh = lifted_li_hh = zero_veh = snap_hh = fragile_stabilized = 0
        for r in rows:
            d = float(r["dist_miles"])
            decay = max(0.35, 1.0 - (d / max(radius * 1.4, 0.5)))
            li_hh_est = int(r["households"] * (r["poverty_rate"] / 100.0))
            lifted = int(round(li_hh_est * profile["lift_factor"] * decay))
            zv = int(round(r["zero_vehicle_households"] * profile["lift_factor"] * decay))
            sn = int(round(r["snap_households"] * profile["lift_factor"] * decay))
            total_hh += int(r["households"])
            lifted_li_hh += lifted
            zero_veh += zv
            snap_hh += sn
            if r["desert_status"] == "fragile_single_grocer":
                fragile_stabilized += 1
            impacted.append(
                {
                    "tract_fips": r["tract_fips"],
                    "community_name": r["community_name"],
                    "county_name": r["county_name"],
                    "state_abbr": r["state_abbr"],
                    "urban_rural": r["urban_rural"],
                    "distance_miles": d,
                    "current_status": r["desert_status"],
                    "severity_before": r["desert_severity_score"],
                    "severity_after": round(max(12.0, r["desert_severity_score"] * (1.0 - 0.42 * decay)), 1),
                    "low_income_households_lifted": lifted,
                    "zero_vehicle_households_reached": zv,
                }
            )
        cost = int(profile["annual_cost_usd"])
        upgrade_candidates = [
            res.model_dump()
            for res in self.list_resources(
                resource_type="corner_store_candidate",
                near_lat=target_lat,
                near_lon=target_lon,
                max_miles=max(radius * 1.5, 5.0),
                limit=5,
            )
        ]
        sim = InterventionSimulation(
            simulation_id=f"sim-{uuid.uuid4().hex[:8]}",
            intervention_type=intervention_type,
            target_lat=target_lat,
            target_lon=target_lon,
            target_label=target_label,
            coverage_radius_miles=round(radius, 2),
            estimated_annual_cost_usd=cost,
            tracts_impacted=impacted,
            total_households_reached=total_hh,
            low_income_households_lifted=lifted_li_hh,
            zero_vehicle_households_reached=zero_veh,
            snap_households_reached=snap_hh,
            cost_per_household_lifted_usd=round(cost / max(lifted_li_hh, 1), 2),
            fragile_tracts_stabilized=fragile_stabilized,
            recommended_grant_programs=list(profile["grants"]),
            upgrade_candidates_nearby=upgrade_candidates,
        )
        # Best-effort audit log insert into BigQuery
        try:
            self.client.insert_rows_json(
                f"{self.project_id}.{self.dataset_id}.interventions_log",
                [
                    {
                        "simulation_id": sim.simulation_id,
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "intervention_type": sim.intervention_type,
                        "target_label": sim.target_label,
                        "target_lat": sim.target_lat,
                        "target_lon": sim.target_lon,
                        "coverage_radius_miles": sim.coverage_radius_miles,
                        "estimated_annual_cost_usd": sim.estimated_annual_cost_usd,
                        "low_income_households_lifted": sim.low_income_households_lifted,
                        "zero_vehicle_households_reached": sim.zero_vehicle_households_reached,
                        "payload_json": json.dumps(sim.model_dump()),
                    }
                ],
            )
        except Exception:
            pass
        return sim

    def compare_interventions(
        self,
        target_lat: float,
        target_lon: float,
        target_label: str,
    ) -> dict[str, Any]:
        sims = [
            self.simulate_intervention(itype, target_lat, target_lon, target_label)
            for itype in ("corner_store_upgrade", "farmers_market_snap", "mobile_pantry", "community_cold_hub")
        ]
        by_cost = sorted(sims, key=lambda s: s.cost_per_household_lifted_usd)
        by_reach = sorted(sims, key=lambda s: s.low_income_households_lifted, reverse=True)
        return {
            "target_label": target_label,
            "target_lat": target_lat,
            "target_lon": target_lon,
            "best_cost_efficiency": by_cost[0].intervention_type,
            "highest_total_reach": by_reach[0].intervention_type,
            "comparisons": [s.model_dump() for s in by_cost],
        }


_REPO_SINGLETON: LocalSQLiteRepository | BigQueryGISRepository | None = None


def get_repository(settings: Settings | None = None) -> LocalSQLiteRepository | BigQueryGISRepository:
    global _REPO_SINGLETON
    if _REPO_SINGLETON is not None:
        return _REPO_SINGLETON

    cfg = settings or get_settings()
    if cfg.data_backend in ("bigquery", "auto") and cfg.effective_bq_project:
        try:
            _REPO_SINGLETON = BigQueryGISRepository(cfg.effective_bq_project, cfg.bigquery_dataset)
            return _REPO_SINGLETON
        except Exception:
            if cfg.data_backend == "bigquery":
                raise

    _REPO_SINGLETON = LocalSQLiteRepository(cfg.resolved_local_db_path)
    return _REPO_SINGLETON


def reset_repository_cache() -> None:
    global _REPO_SINGLETON
    _REPO_SINGLETON = None
