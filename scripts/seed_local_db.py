"""Seed or reset the local SQLite geospatial mirror database."""

from __future__ import annotations

import argparse
from harvestbridge.config import get_settings
from harvestbridge.data_layer import LocalSQLiteRepository
from harvestbridge.seed_data import SEED_RESOURCES, SEED_TRACTS


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed local HarvestBridge SQLite database.")
    parser.add_argument("--reset", action="store_true", help="Delete existing DB before seeding.")
    args = parser.parse_args()

    settings = get_settings()
    db_path = settings.resolved_local_db_path
    if args.reset and db_path.exists():
        db_path.unlink()

    repo = LocalSQLiteRepository(db_path)
    n_tracts = repo.upsert_tracts(SEED_TRACTS)
    n_res = repo.upsert_resources(SEED_RESOURCES)
    print(f"Seeded {db_path}: {n_tracts} census tracts, {n_res} food resources.")
    for scope in ("oregon", "pnw", "us"):
        s = repo.summary_metrics(scope=scope)  # type: ignore[arg-type]
        print(
            f"  [{scope.upper()}] tracts={s['total_tracts_monitored']} "
            f"deserts={s['active_desert_tracts']} fragile={s['fragile_single_grocer_tracts']} "
            f"pop_in_deserts={s['population_in_deserts']:,}"
        )


if __name__ == "__main__":
    main()
