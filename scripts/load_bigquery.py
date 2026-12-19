"""Load HarvestBridge food-desert tracts and resources into Google Cloud BigQuery GIS.

Creates dataset `<project>.food_equity` and tables:
  - census_food_deserts (with GEOGRAPHY column `geom`)
  - food_resources      (with GEOGRAPHY column `geom`)
  - interventions_log   (audit log for planner simulations)

Usage:
  uv run python scripts/load_bigquery.py --project YOUR_GCP_PROJECT_ID --dataset food_equity
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
from typing import Any

from harvestbridge.config import get_settings
from harvestbridge.seed_data import SEED_RESOURCES, SEED_TRACTS


def _load_rows_from_sqlite(db_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not db_path.exists():
        return SEED_TRACTS, SEED_RESOURCES
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        tracts = [dict(r) for r in conn.execute("SELECT * FROM census_food_deserts").fetchall()]
        resources = [dict(r) for r in conn.execute("SELECT * FROM food_resources").fetchall()]
        for t in tracts:
            t["is_low_income"] = bool(t["is_low_income"])
            t["is_food_desert_1_10"] = bool(t["is_food_desert_1_10"])
            t["is_food_desert_half_20"] = bool(t["is_food_desert_half_20"])
        for res in resources:
            for b in (
                "accepts_snap",
                "accepts_wic",
                "double_up_food_bucks",
                "has_fresh_produce",
                "transit_accessible",
            ):
                res[b] = bool(res[b])
        return tracts or SEED_TRACTS, resources or SEED_RESOURCES
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload HarvestBridge dataset to BigQuery GIS.")
    parser.add_argument("--project", required=True, help="Google Cloud Project ID")
    parser.add_argument("--dataset", default="food_equity", help="BigQuery dataset name")
    parser.add_argument("--location", default="US", help="BigQuery dataset location")
    args = parser.parse_args()

    from google.cloud import bigquery

    settings = get_settings()
    tracts, resources = _load_rows_from_sqlite(settings.resolved_local_db_path)

    client = bigquery.Client(project=args.project)
    dataset_ref = bigquery.Dataset(f"{args.project}.{args.dataset}")
    dataset_ref.location = args.location
    client.create_dataset(dataset_ref, exists_ok=True)
    print(f"Dataset ready: {args.project}.{args.dataset}")

    # Load staging tables, then materialize GEOGRAPHY `geom` column in final GIS tables
    tracts_staging = f"{args.project}.{args.dataset}._staging_census_food_deserts"
    res_staging = f"{args.project}.{args.dataset}._staging_food_resources"

    job_cfg = bigquery.LoadJobConfig(
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        autodetect=True,
    )
    client.load_table_from_json(tracts, tracts_staging, job_config=job_cfg).result()
    client.load_table_from_json(resources, res_staging, job_config=job_cfg).result()

    client.query(
        f"""
        CREATE OR REPLACE TABLE `{args.project}.{args.dataset}.census_food_deserts` AS
        SELECT LPAD(CAST(tract_fips AS STRING), 11, '0') AS tract_fips,
               * EXCEPT(tract_fips),
               ST_GEOGPOINT(lon, lat) AS geom
        FROM `{tracts_staging}`
        """
    ).result()

    client.query(
        f"""
        CREATE OR REPLACE TABLE `{args.project}.{args.dataset}.food_resources` AS
        SELECT LPAD(CAST(zip_code AS STRING), 5, '0') AS zip_code,
               * EXCEPT(zip_code),
               ST_GEOGPOINT(lon, lat) AS geom
        FROM `{res_staging}`
        """
    ).result()

    client.delete_table(tracts_staging, not_found_ok=True)
    client.delete_table(res_staging, not_found_ok=True)

    client.query(
        f"""
        CREATE TABLE IF NOT EXISTS `{args.project}.{args.dataset}.interventions_log` (
            simulation_id STRING,
            created_at TIMESTAMP,
            intervention_type STRING,
            target_label STRING,
            target_lat FLOAT64,
            target_lon FLOAT64,
            coverage_radius_miles FLOAT64,
            estimated_annual_cost_usd INT64,
            low_income_households_lifted INT64,
            zero_vehicle_households_reached INT64,
            payload_json STRING
        )
        """
    ).result()

    print(
        f"Loaded {len(tracts)} tracts and {len(resources)} resources into "
        f"`{args.project}.{args.dataset}` with BigQuery GEOGRAPHY columns."
    )


if __name__ == "__main__":
    main()
