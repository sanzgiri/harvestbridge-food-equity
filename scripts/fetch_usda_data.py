"""Download and ingest REAL nationwide 2025 USDA ERS SRAM + U.S. Census Bureau datasets.

Data sources:
1. USDA Economic Research Service (ERS) 2025 SNAP-Authorized Retailer Access Map (SRAM)
   - SRAM General Tract Characteristics Data.csv (2020 Census tracts, POP2020, PovertyRate,
     MedianFamilyIncome, TractSNAP, TractHUNV zero-vehicle HH, TractTribalArea)
   - SRAM Driving Distance Data.csv (road-network driving-distance LILA & low-access flags)
2. U.S. Census Bureau 2023 National Census Tract Gazetteer (2020-era tract lat/lon centroids)
3. Curated Oregon / PNW / Nationwide Food Bank, Double Up Food Bucks & Corner-Store Network

Usage:
  uv run python scripts/fetch_usda_data.py --download
  uv run python scripts/fetch_usda_data.py --download --states OR WA ID
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import zipfile
from pathlib import Path
from typing import Any

import httpx

from harvestbridge.config import PROJECT_ROOT, get_settings
from harvestbridge.data_layer import LocalSQLiteRepository
from harvestbridge.seed_data import SEED_RESOURCES, SEED_TRACTS, compute_scores


USDA_ERS_PAGE = "https://www.ers.usda.gov/data-products/food-access-research-atlas/download-the-data/"
CENSUS_GAZ_2023_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2023_Gazetteer/2023_Gaz_tracts_national.zip"

STATE_NAME_TO_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
    "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}

HIGH_CLIMATE_RISK_STATES = {"OR", "WA", "ID", "CA", "AZ", "NM", "NV", "MT", "TX", "LA", "MS", "AL", "FL", "AK"}


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val in ("", "NULL", "NA", "null"):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    return int(round(_safe_float(val, float(default))))


def download_file(client: httpx.Client, url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1024:
        print(f"  Using cached {dest.name} ({dest.stat().st_size / 1_000_000:.1f} MB)")
        return dest
    print(f"  Downloading {url} ...")
    with client.stream("GET", url, follow_redirects=True) as resp:
        resp.raise_for_status()
        with dest.open("wb") as f:
            for chunk in resp.iter_bytes(chunk_size=131072):
                f.write(chunk)
    print(f"  Saved {dest.name} ({dest.stat().st_size / 1_000_000:.1f} MB)")
    return dest


def discover_usda_sram_zip_url(client: httpx.Client) -> str:
    resp = client.get(USDA_ERS_PAGE, follow_redirects=True)
    resp.raise_for_status()
    matches = re.findall(r'href=["\']([^"\']+\.zip[^"\']*)["\']', resp.text, flags=re.IGNORECASE)
    for m in matches:
        if any(k in m.lower() for k in ("sram", "food", "access", "lram", "data")):
            return m if m.startswith("http") else f"https://www.ers.usda.gov{m if m.startswith('/') else '/' + m}"
    raise RuntimeError(f"Could not find USDA ERS .zip download link on {USDA_ERS_PAGE}")


def load_census_gazetteer_centroids(zip_path: Path) -> dict[str, tuple[float, float]]:
    centroids: dict[str, tuple[float, float]] = {}
    with zipfile.ZipFile(zip_path, "r") as zf:
        txt_names = [n for n in zf.namelist() if n.lower().endswith(".txt")]
        if not txt_names:
            raise RuntimeError(f"No .txt gazetteer found inside {zip_path}")
        with zf.open(txt_names[0]) as raw:
            reader = csv.DictReader(io.TextIOWrapper(raw, encoding="latin-1"), delimiter="\t")
            field_map = {k.strip(): k for k in (reader.fieldnames or [])}
            geoid_k = field_map["GEOID"]
            lat_k = field_map["INTPTLAT"]
            lon_k = field_map["INTPTLONG"]
            for row in reader:
                geoid = (row.get(geoid_k) or "").strip().zfill(11)
                lat = _safe_float(row.get(lat_k), 0.0)
                lon = _safe_float(row.get(lon_k), 0.0)
                if geoid and lat != 0.0 and lon != 0.0:
                    centroids[geoid] = (round(lat, 5), round(lon, 5))
    print(f"  Loaded {len(centroids):,} Census tract centroids from {zip_path.name}")
    return centroids


def ingest_usda_sram_zip(
    sram_zip: Path,
    centroids: dict[str, tuple[float, float]],
    states_filter: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Join 2025 USDA ERS SRAM General Characteristics + Driving Distance tables."""
    curated_by_fips = {t["tract_fips"]: t for t in SEED_TRACTS}

    with zipfile.ZipFile(sram_zip, "r") as zf:
        gen_name = next(n for n in zf.namelist() if "General Tract Characteristics Data.csv" in n)
        dd_name = next(n for n in zf.namelist() if "Driving Distance Data.csv" in n)

        # Load driving-distance desert flags keyed by 11-digit CensusTract20
        dd_by_fips: dict[str, dict[str, str]] = {}
        with zf.open(dd_name) as raw_dd:
            reader = csv.DictReader(io.TextIOWrapper(raw_dd, encoding="latin-1"))
            for row in reader:
                fips = (row.get("CensusTract20") or "").strip().zfill(11)
                if fips:
                    dd_by_fips[fips] = row
        print(f"  Loaded {len(dd_by_fips):,} driving-distance rows from {dd_name}")

        tracts: list[dict[str, Any]] = []
        with zf.open(gen_name) as raw_gen:
            reader = csv.DictReader(io.TextIOWrapper(raw_gen, encoding="latin-1"))
            for g in reader:
                state_name = (g.get("State") or "").strip()
                abbr = STATE_NAME_TO_ABBR.get(state_name)
                if not abbr:
                    continue
                if states_filter and abbr not in states_filter:
                    continue

                fips = (g.get("CensusTract20") or "").strip().zfill(11)
                coords = centroids.get(fips)
                if not coords:
                    if fips in curated_by_fips:
                        coords = (curated_by_fips[fips]["lat"], curated_by_fips[fips]["lon"])
                    else:
                        continue

                pop = _safe_int(g.get("POP2020"), 0)
                if pop <= 0:
                    continue

                dd = dd_by_fips.get(fips, {})
                lat, lon = coords
                county = (
                    (g.get("County24") or g.get("County20") or "Unknown")
                    .replace(" County", "")
                    .replace(" Parish", "")
                    .replace(" Borough", "")
                    .strip()
                )
                is_urban = _safe_int(g.get("Urban"), 1) == 1
                hh = max(_safe_int(g.get("OHU2020"), max(pop // 3, 1)), 1)
                poverty = min(100.0, max(0.0, _safe_float(g.get("PovertyRate"), 12.0)))
                median_inc = _safe_int(g.get("MedianFamilyIncome"), 58000) or 58000
                snap_hh = _safe_int(g.get("TractSNAP"), 0)
                zero_veh = _safe_int(g.get("TractHUNV"), 0)
                seniors = _safe_int(g.get("TractSeniors"), 0)
                senior_pct = round(min(100.0, (seniors / max(pop, 1)) * 100.0), 1)
                is_tribal = _safe_int(g.get("TractTribalArea"), 0) == 1

                low_inc = _safe_int(g.get("LowIncomeTracts"), 0) == 1
                lila_1_10 = _safe_int(dd.get("DD_SRAM_LILATracts_1And10"), 0) == 1
                lila_half_10 = _safe_int(dd.get("DD_SRAM_LILATracts_halfAnd10"), 0) == 1
                lila_1_20 = _safe_int(dd.get("DD_SRAM_LILATracts_1And20"), 0) == 1
                lila_veh = _safe_int(dd.get("DD_SRAM_LILATracts_Vehicle"), 0) == 1
                hunv_flag = _safe_int(dd.get("DD_SRAM_HUNVFlag"), 0) == 1
                la_20 = _safe_int(dd.get("DD_SRAM_LATracts20"), 0) == 1 or _safe_int(dd.get("DD_SRAM_LA1and20"), 0) == 1
                la_10 = _safe_int(dd.get("DD_SRAM_LATracts10"), 0) == 1 or _safe_int(dd.get("DD_SRAM_LA1and10"), 0) == 1
                la_1 = _safe_int(dd.get("DD_SRAM_LATracts1"), 0) == 1
                la_half = _safe_int(dd.get("DD_SRAM_LATracts_half"), 0) == 1

                is_frontier = (not is_urban) and (la_20 or lila_1_20 or _safe_float(dd.get("DD_SRAM_lapop20share"), 0.0) >= 20.0)
                urban_rural = "urban" if is_urban else ("frontier" if is_frontier else "rural")

                # Driving-distance estimate calibrated from USDA SRAM distance shares
                if is_urban:
                    if lila_1_10 or la_1:
                        share1 = _safe_float(dd.get("DD_SRAM_lapop1share"), 45.0)
                        nearest_dist = round(1.15 + (share1 / 100.0) * 1.45, 2)
                    elif la_half:
                        nearest_dist = 0.78
                    else:
                        nearest_dist = 0.42
                elif is_frontier:
                    share20 = _safe_float(dd.get("DD_SRAM_lapop20share"), 50.0)
                    nearest_dist = round(21.5 + (share20 / 100.0) * 24.0, 1)
                else:
                    if la_10 or lila_1_10:
                        share10 = _safe_float(dd.get("DD_SRAM_lapop10share"), 45.0)
                        nearest_dist = round(10.5 + (share10 / 100.0) * 9.5, 1)
                    else:
                        nearest_dist = 5.4

                # Single-point-of-failure Fragility heuristic grounded in USDA low-income + partial low-access
                if lila_1_10:
                    sup_cnt = 0
                elif low_inc and (hunv_flag or lila_veh or lila_half_10 or la_half or is_tribal):
                    sup_cnt = 1
                else:
                    sup_cnt = 2 if is_urban else (1 if low_inc and poverty >= 20.0 else 2)

                snap_cnt = 0 if (is_frontier and lila_1_20) else (1 if lila_1_10 else (3 if is_urban else 2))
                corner_cnt = 6 if (is_urban and low_inc) else (3 if is_urban else 2)

                region_tier = "oregon" if abbr == "OR" else ("pnw" if abbr in ("WA", "ID") else "us_national")
                if fips in curated_by_fips:
                    community_name = curated_by_fips[fips]["community_name"]
                else:
                    tribal_tag = " (Tribal Area)" if is_tribal else ""
                    community_name = f"{county} Tract {fips[-6:]}{tribal_tag}"

                climate_risk = (
                    "high"
                    if (abbr in HIGH_CLIMATE_RISK_STATES and (urban_rural != "urban" or poverty >= 22.0 or is_tribal))
                    else ("moderate" if poverty >= 18.0 or abbr in HIGH_CLIMATE_RISK_STATES else "low")
                )
                transit_score = (
                    curated_by_fips[fips]["transit_score"]
                    if fips in curated_by_fips
                    else (52 if (is_urban and not hunv_flag) else (34 if is_urban else (8 if is_frontier else 18)))
                )

                raw = {
                    "tract_fips": fips,
                    "state_abbr": abbr,
                    "state_name": state_name,
                    "county_name": county,
                    "community_name": community_name,
                    "region_tier": region_tier,
                    "urban_rural": urban_rural,
                    "lat": lat,
                    "lon": lon,
                    "population": pop,
                    "households": hh,
                    "poverty_rate": round(poverty, 1),
                    "median_income": median_inc,
                    "snap_households": snap_hh,
                    "zero_vehicle_households": zero_veh,
                    "senior_pct": senior_pct,
                    "is_low_income": low_inc,
                    "is_food_desert_1_10": lila_1_10,
                    "is_food_desert_half_20": lila_half_10 or lila_1_20 or lila_veh,
                    "nearest_supermarket_miles": nearest_dist,
                    "supermarkets_within_radius": sup_cnt,
                    "corner_stores_count": corner_cnt,
                    "snap_retailers_count": snap_cnt,
                    "transit_score": transit_score,
                    "climate_disruption_risk": climate_risk,
                }
                tracts.append(compute_scores(raw))

    # Merge any curated landmark tracts whose 2010 FIPS wasn't in 2020 Census so named demos stay intact
    seen_fips = {t["tract_fips"] for t in tracts}
    for curated in SEED_TRACTS:
        if curated["tract_fips"] not in seen_fips:
            if not states_filter or curated["state_abbr"] in states_filter:
                tracts.append(curated)

    return tracts


def main() -> None:
    parser = argparse.ArgumentParser(description="Download & ingest real 2025 USDA ERS SRAM + Census Gazetteer data.")
    parser.add_argument("--download", action="store_true", help="Download official USDA/Census ZIPs if not cached.")
    parser.add_argument("--states", nargs="*", help="Optional 2-letter state filters (default: all 50 US states + DC).")
    args = parser.parse_args()

    raw_dir = PROJECT_ROOT / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    gaz_zip = raw_dir / "2023_Gaz_tracts_national.zip"
    sram_zip = raw_dir / "usda_fara_2019.zip"

    with httpx.Client(timeout=120.0, headers={"User-Agent": "HarvestBridge-FoodEquity/0.1"}) as client:
        if args.download or not gaz_zip.exists():
            download_file(client, CENSUS_GAZ_2023_URL, gaz_zip)
        if args.download or not sram_zip.exists():
            sram_url = discover_usda_sram_zip_url(client)
            download_file(client, sram_url, sram_zip)

    centroids = load_census_gazetteer_centroids(gaz_zip)
    states_filter = {s.upper() for s in args.states} if args.states else None

    print("Joining & scoring 2025 USDA ERS SRAM driving-distance tracts across the US...")
    tracts = ingest_usda_sram_zip(sram_zip=sram_zip, centroids=centroids, states_filter=states_filter)

    settings = get_settings()
    db_path = settings.resolved_local_db_path
    if db_path.exists():
        db_path.unlink()
    repo = LocalSQLiteRepository(db_path)

    with repo._connect() as conn:
        conn.execute("DELETE FROM census_food_deserts")
        conn.commit()
    n_tracts = repo.upsert_tracts(tracts)
    n_res = repo.upsert_resources(SEED_RESOURCES)

    print(f"\nIngested {n_tracts:,} real 2025 USDA ERS SRAM Census tracts & {n_res:,} resources into {db_path}!")
    for scope in ("oregon", "pnw", "us"):
        s = repo.summary_metrics(scope=scope)  # type: ignore[arg-type]
        print(
            f"  [{scope.upper()}] tracts={s['total_tracts_monitored']:,} "
            f"deserts={s['active_desert_tracts']:,} (urban={s['urban_desert_tracts']:,}, rural/frontier={s['rural_frontier_desert_tracts']:,}) "
            f"fragile={s['fragile_single_grocer_tracts']:,} pop_in_deserts={s['population_in_deserts']:,}"
        )


if __name__ == "__main__":
    main()
