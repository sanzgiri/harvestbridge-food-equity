"""Curated USDA FARA + US Census ACS + Oregon/PNW/US Food Equity seed dataset.

Models 46 geographically grounded census tracts across:
- Oregon pilot (20 tracts: urban transit deserts, rural/frontier/tribal deserts, and fragile single-grocer tracts)
- Pacific Northwest expansion (12 tracts across Washington and Idaho)
- Nationwide US expansion (14 tracts across every US Census region)

Plus 44 realistic food resources (food banks/pantries, Double Up Food Bucks farmers markets,
SNAP grocers, and non-SNAP / low-produce corner store upgrade candidates).

Use `scripts/fetch_usda_data.py` to ingest the full 72,000+ tract USDA Food Access Research Atlas CSV
into the exact same SQLite / BigQuery GIS schema.
"""

from __future__ import annotations

from typing import Any


def compute_scores(row: dict[str, Any]) -> dict[str, Any]:
    """Compute desert_severity_score, fragility_score, desert_status, and primary_barrier."""
    urban_rural = row["urban_rural"]
    dist = float(row["nearest_supermarket_miles"])
    poverty = float(row["poverty_rate"])
    hh = max(int(row["households"]), 1)
    zero_veh_pct = (int(row["zero_vehicle_households"]) / hh) * 100.0
    snap_pct = (int(row["snap_households"]) / hh) * 100.0
    transit = int(row["transit_score"])
    sup_cnt = int(row["supermarkets_within_radius"])
    climate_bonus = {"low": 0.0, "moderate": 6.0, "high": 14.0}[row["climate_disruption_risk"]]

    # Normalize distance against USDA LILA thresholds (1 mi urban, 10 mi rural, 20 mi frontier)
    dist_denom = 2.5 if urban_rural == "urban" else (25.0 if urban_rural == "rural" else 45.0)
    dist_score = min(100.0, (dist / dist_denom) * 100.0)

    transit_deficit = max(0.0, 100.0 - transit) if urban_rural == "urban" else 65.0
    severity = (
        0.34 * dist_score
        + 0.22 * min(100.0, poverty * 2.4)
        + 0.18 * min(100.0, zero_veh_pct * 3.2)
        + 0.14 * min(100.0, snap_pct * 2.5)
        + 0.12 * transit_deficit
    )
    if sup_cnt == 0:
        severity = min(100.0, severity + 8.0)
    severity = round(min(100.0, max(5.0, severity)), 1)

    # Single-point-of-failure Fragility Score:
    # Highest when a tract has exactly 1 anchor supermarket (not yet 0) + high poverty/zero-vehicle/climate risk
    if sup_cnt == 1:
        fragility = (
            48.0
            + min(20.0, poverty * 0.7)
            + min(18.0, zero_veh_pct * 0.9)
            + climate_bonus
        )
    elif sup_cnt == 0:
        fragility = 35.0 + min(25.0, poverty * 0.8) + climate_bonus
    else:
        fragility = max(8.0, 22.0 - sup_cnt * 4.0 + climate_bonus * 0.4)
    fragility = round(min(100.0, max(5.0, fragility)), 1)

    if row["is_food_desert_1_10"] and severity >= 68.0:
        status = "severe_desert"
    elif row["is_food_desert_1_10"] or row["is_food_desert_half_20"]:
        status = "moderate_desert"
    elif sup_cnt == 1 and fragility >= 68.0:
        status = "fragile_single_grocer"
    else:
        status = "adequate"

    # Determine dominant root cause barrier
    if status == "fragile_single_grocer":
        barrier = "Single anchor grocer dependency (1 store closure triggers food desert)"
    elif urban_rural == "frontier":
        barrier = f"Frontier distance ({dist:.1f} mi to grocer) & seasonal supply/weather disruption"
    elif urban_rural == "rural" and dist >= 10.0:
        barrier = f"Rural travel distance ({dist:.1f} mi) & limited SNAP fresh-produce retail"
    elif zero_veh_pct >= 16.0:
        barrier = f"High zero-vehicle households ({zero_veh_pct:.0f}%) & low transit frequency"
    elif row["corner_stores_count"] >= 4 and row["snap_retailers_count"] <= 2:
        barrier = "Food swamp / SNAP & fresh-produce gap at existing corner stores"
    else:
        barrier = "Low-income access gap & limited affordable fresh produce options"

    enriched = dict(row)
    enriched["desert_severity_score"] = severity
    enriched["fragility_score"] = fragility
    enriched["desert_status"] = status
    enriched["primary_barrier"] = barrier
    return enriched


RAW_TRACTS: list[dict[str, Any]] = [
    # ================= OREGON PILOT (20 TRACTS) =================
    {
        "tract_fips": "41051009804", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Multnomah", "community_name": "East Portland / Rockwood",
        "region_tier": "oregon", "urban_rural": "urban", "lat": 45.5186, "lon": -122.4812,
        "population": 6840, "households": 2410, "poverty_rate": 29.4, "median_income": 43800,
        "snap_households": 742, "zero_vehicle_households": 485, "senior_pct": 12.1,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.65, "supermarkets_within_radius": 0,
        "corner_stores_count": 7, "snap_retailers_count": 2, "transit_score": 52,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "41051008301", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Multnomah", "community_name": "Lents / Powellhurst-Gilbert",
        "region_tier": "oregon", "urban_rural": "urban", "lat": 45.4834, "lon": -122.5489,
        "population": 6120, "households": 2190, "poverty_rate": 24.8, "median_income": 48900,
        "snap_households": 610, "zero_vehicle_households": 395, "senior_pct": 14.3,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.42, "supermarkets_within_radius": 0,
        "corner_stores_count": 6, "snap_retailers_count": 2, "transit_score": 56,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "41051007300", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Multnomah", "community_name": "Cully / NE Portland",
        "region_tier": "oregon", "urban_rural": "urban", "lat": 45.5625, "lon": -122.6012,
        "population": 5290, "households": 1960, "poverty_rate": 21.5, "median_income": 54200,
        "snap_households": 445, "zero_vehicle_households": 310, "senior_pct": 13.8,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 0.92, "supermarkets_within_radius": 1,
        "corner_stores_count": 5, "snap_retailers_count": 2, "transit_score": 60,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "41051010408", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Multnomah", "community_name": "East Gresham (Fragile Single-Grocer)",
        "region_tier": "oregon", "urban_rural": "urban", "lat": 45.5028, "lon": -122.4110,
        "population": 5980, "households": 2250, "poverty_rate": 23.1, "median_income": 51600,
        "snap_households": 530, "zero_vehicle_households": 360, "senior_pct": 15.2,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": False,
        "nearest_supermarket_miles": 0.78, "supermarkets_within_radius": 1,
        "corner_stores_count": 4, "snap_retailers_count": 3, "transit_score": 49,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41045970500", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Malheur", "community_name": "Nyssa / Rural Malheur Valley",
        "region_tier": "oregon", "urban_rural": "frontier", "lat": 43.8771, "lon": -117.0012,
        "population": 4120, "households": 1440, "poverty_rate": 28.9, "median_income": 41200,
        "snap_households": 438, "zero_vehicle_households": 155, "senior_pct": 18.6,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 24.5, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 12,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41045970100", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Malheur", "community_name": "Jordan Valley / Southern Malheur",
        "region_tier": "oregon", "urban_rural": "frontier", "lat": 42.9746, "lon": -117.0532,
        "population": 1680, "households": 690, "poverty_rate": 24.3, "median_income": 44100,
        "snap_households": 175, "zero_vehicle_households": 58, "senior_pct": 23.4,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 48.2, "supermarkets_within_radius": 0,
        "corner_stores_count": 1, "snap_retailers_count": 0, "transit_score": 5,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41025960100", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Harney", "community_name": "Burns / Hines & Burns Paiute",
        "region_tier": "oregon", "urban_rural": "frontier", "lat": 43.5863, "lon": -119.0541,
        "population": 3590, "households": 1520, "poverty_rate": 22.8, "median_income": 45600,
        "snap_households": 365, "zero_vehicle_households": 148, "senior_pct": 24.1,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 31.4, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 10,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41037960200", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Lake", "community_name": "Lakeview / Christmas Valley",
        "region_tier": "oregon", "urban_rural": "frontier", "lat": 42.1888, "lon": -120.3458,
        "population": 3180, "households": 1390, "poverty_rate": 23.6, "median_income": 44800,
        "snap_households": 320, "zero_vehicle_households": 122, "senior_pct": 25.7,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 36.8, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 8,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41035970400", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Klamath", "community_name": "Chiloquin / Klamath Tribes Corridor",
        "region_tier": "oregon", "urban_rural": "rural", "lat": 42.5774, "lon": -121.8661,
        "population": 3440, "households": 1380, "poverty_rate": 27.9, "median_income": 40900,
        "snap_households": 412, "zero_vehicle_households": 170, "senior_pct": 21.8,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 27.6, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 14,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41035971500", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Klamath", "community_name": "South Klamath Falls / Altamont",
        "region_tier": "oregon", "urban_rural": "urban", "lat": 42.1994, "lon": -121.7418,
        "population": 5410, "households": 2180, "poverty_rate": 25.4, "median_income": 43200,
        "snap_households": 595, "zero_vehicle_households": 340, "senior_pct": 18.2,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.85, "supermarkets_within_radius": 0,
        "corner_stores_count": 5, "snap_retailers_count": 2, "transit_score": 32,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41031940000", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Jefferson", "community_name": "Warm Springs / Madras West",
        "region_tier": "oregon", "urban_rural": "rural", "lat": 44.7634, "lon": -121.2662,
        "population": 3890, "households": 1140, "poverty_rate": 32.1, "median_income": 38400,
        "snap_households": 420, "zero_vehicle_households": 184, "senior_pct": 11.4,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 16.4, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 18,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41047000702", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Marion", "community_name": "North Salem / Lancaster Corridor",
        "region_tier": "oregon", "urban_rural": "urban", "lat": 44.9692, "lon": -122.9815,
        "population": 7120, "households": 2490, "poverty_rate": 26.2, "median_income": 45100,
        "snap_households": 715, "zero_vehicle_households": 420, "senior_pct": 13.5,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.54, "supermarkets_within_radius": 0,
        "corner_stores_count": 6, "snap_retailers_count": 2, "transit_score": 44,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "41039002504", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Lane", "community_name": "West Eugene / Bethel-Danebo",
        "region_tier": "oregon", "urban_rural": "urban", "lat": 44.0736, "lon": -123.1642,
        "population": 5840, "households": 2290, "poverty_rate": 22.9, "median_income": 49400,
        "snap_households": 580, "zero_vehicle_households": 355, "senior_pct": 15.6,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.48, "supermarkets_within_radius": 0,
        "corner_stores_count": 5, "snap_retailers_count": 2, "transit_score": 48,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "41029000202", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Jackson", "community_name": "West Medford / Phoenix Recovery Zone",
        "region_tier": "oregon", "urban_rural": "urban", "lat": 42.3235, "lon": -122.8884,
        "population": 5190, "households": 2040, "poverty_rate": 25.1, "median_income": 44700,
        "snap_households": 560, "zero_vehicle_households": 318, "senior_pct": 17.4,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.38, "supermarkets_within_radius": 0,
        "corner_stores_count": 5, "snap_retailers_count": 2, "transit_score": 38,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41033361600", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Josephine", "community_name": "Cave Junction / Illinois Valley",
        "region_tier": "oregon", "urban_rural": "rural", "lat": 42.1629, "lon": -123.6481,
        "population": 4380, "households": 1820, "poverty_rate": 27.4, "median_income": 40100,
        "snap_households": 510, "zero_vehicle_households": 215, "senior_pct": 24.9,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 18.2, "supermarkets_within_radius": 0,
        "corner_stores_count": 3, "snap_retailers_count": 1, "transit_score": 16,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41011000600", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Coos", "community_name": "Coos Bay South / Powers Corridor",
        "region_tier": "oregon", "urban_rural": "rural", "lat": 43.3465, "lon": -124.2179,
        "population": 4260, "households": 1790, "poverty_rate": 23.7, "median_income": 44300,
        "snap_households": 465, "zero_vehicle_households": 238, "senior_pct": 23.8,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 12.9, "supermarkets_within_radius": 0,
        "corner_stores_count": 3, "snap_retailers_count": 1, "transit_score": 24,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "41059950600", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Umatilla", "community_name": "Pendleton East / Mission Corridor",
        "region_tier": "oregon", "urban_rural": "rural", "lat": 45.6721, "lon": -118.7486,
        "population": 4620, "households": 1710, "poverty_rate": 21.8, "median_income": 48200,
        "snap_households": 398, "zero_vehicle_households": 195, "senior_pct": 16.9,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": False,
        "nearest_supermarket_miles": 6.4, "supermarkets_within_radius": 1,
        "corner_stores_count": 3, "snap_retailers_count": 2, "transit_score": 26,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41023960200", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Grant", "community_name": "John Day / Prairie City",
        "region_tier": "oregon", "urban_rural": "frontier", "lat": 44.4160, "lon": -118.9530,
        "population": 2840, "households": 1290, "poverty_rate": 20.6, "median_income": 46900,
        "snap_households": 270, "zero_vehicle_households": 112, "senior_pct": 28.4,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": False,
        "nearest_supermarket_miles": 8.5, "supermarkets_within_radius": 1,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 10,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41069960100", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Wheeler", "community_name": "Fossil / Spray Frontier",
        "region_tier": "oregon", "urban_rural": "frontier", "lat": 44.9979, "lon": -120.2156,
        "population": 1450, "households": 670, "poverty_rate": 22.1, "median_income": 44900,
        "snap_households": 152, "zero_vehicle_households": 64, "senior_pct": 31.2,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 41.5, "supermarkets_within_radius": 0,
        "corner_stores_count": 1, "snap_retailers_count": 0, "transit_score": 4,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "41007950400", "state_abbr": "OR", "state_name": "Oregon",
        "county_name": "Clatsop", "community_name": "Astoria / Seaside Rural (Fragile)",
        "region_tier": "oregon", "urban_rural": "rural", "lat": 46.1572, "lon": -123.8124,
        "population": 3910, "households": 1680, "poverty_rate": 20.9, "median_income": 49100,
        "snap_households": 355, "zero_vehicle_households": 210, "senior_pct": 22.7,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": False,
        "nearest_supermarket_miles": 5.8, "supermarkets_within_radius": 1,
        "corner_stores_count": 3, "snap_retailers_count": 2, "transit_score": 30,
        "climate_disruption_risk": "high",
    },

    # ================= PACIFIC NORTHWEST EXPANSION (12 TRACTS: WA & ID) =================
    {
        "tract_fips": "53053061601", "state_abbr": "WA", "state_name": "Washington",
        "county_name": "Pierce", "community_name": "South Tacoma / Hilltop",
        "region_tier": "pnw", "urban_rural": "urban", "lat": 47.2396, "lon": -122.4534,
        "population": 6420, "households": 2580, "poverty_rate": 27.6, "median_income": 46800,
        "snap_households": 710, "zero_vehicle_households": 540, "senior_pct": 12.8,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.58, "supermarkets_within_radius": 0,
        "corner_stores_count": 8, "snap_retailers_count": 2, "transit_score": 55,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "53033026200", "state_abbr": "WA", "state_name": "Washington",
        "county_name": "King", "community_name": "Skyway / South Rainier Valley",
        "region_tier": "pnw", "urban_rural": "urban", "lat": 47.4931, "lon": -122.2442,
        "population": 6890, "households": 2440, "poverty_rate": 22.4, "median_income": 56200,
        "snap_households": 590, "zero_vehicle_households": 415, "senior_pct": 14.1,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.72, "supermarkets_within_radius": 0,
        "corner_stores_count": 6, "snap_retailers_count": 2, "transit_score": 51,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "53077001502", "state_abbr": "WA", "state_name": "Washington",
        "county_name": "Yakima", "community_name": "East Yakima / Terrace Heights",
        "region_tier": "pnw", "urban_rural": "urban", "lat": 46.6021, "lon": -120.4832,
        "population": 6180, "households": 2010, "poverty_rate": 30.8, "median_income": 41500,
        "snap_households": 675, "zero_vehicle_households": 350, "senior_pct": 13.2,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.62, "supermarkets_within_radius": 0,
        "corner_stores_count": 6, "snap_retailers_count": 2, "transit_score": 35,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "53077940003", "state_abbr": "WA", "state_name": "Washington",
        "county_name": "Yakima", "community_name": "Toppenish / Yakama Nation",
        "region_tier": "pnw", "urban_rural": "rural", "lat": 46.3774, "lon": -120.3087,
        "population": 5240, "households": 1520, "poverty_rate": 33.4, "median_income": 37900,
        "snap_households": 540, "zero_vehicle_households": 230, "senior_pct": 11.9,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 14.8, "supermarkets_within_radius": 0,
        "corner_stores_count": 3, "snap_retailers_count": 1, "transit_score": 20,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "53063000200", "state_abbr": "WA", "state_name": "Washington",
        "county_name": "Spokane", "community_name": "Hillyard / NE Spokane",
        "region_tier": "pnw", "urban_rural": "urban", "lat": 47.7052, "lon": -117.3612,
        "population": 5760, "households": 2240, "poverty_rate": 28.1, "median_income": 42700,
        "snap_households": 665, "zero_vehicle_households": 430, "senior_pct": 14.9,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.68, "supermarkets_within_radius": 0,
        "corner_stores_count": 5, "snap_retailers_count": 2, "transit_score": 42,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "53047970200", "state_abbr": "WA", "state_name": "Washington",
        "county_name": "Okanogan", "community_name": "Omak / Okanogan Frontier",
        "region_tier": "pnw", "urban_rural": "frontier", "lat": 48.4110, "lon": -119.5276,
        "population": 3620, "households": 1490, "poverty_rate": 24.9, "median_income": 43100,
        "snap_households": 385, "zero_vehicle_households": 152, "senior_pct": 22.3,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 26.2, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 12,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "53027001000", "state_abbr": "WA", "state_name": "Washington",
        "county_name": "Grays Harbor", "community_name": "Aberdeen South (Fragile)",
        "region_tier": "pnw", "urban_rural": "rural", "lat": 46.9685, "lon": -123.8157,
        "population": 4310, "households": 1760, "poverty_rate": 24.2, "median_income": 44500,
        "snap_households": 445, "zero_vehicle_households": 260, "senior_pct": 19.8,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": False,
        "nearest_supermarket_miles": 2.4, "supermarkets_within_radius": 1,
        "corner_stores_count": 4, "snap_retailers_count": 2, "transit_score": 31,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "53021020200", "state_abbr": "WA", "state_name": "Washington",
        "county_name": "Franklin", "community_name": "East Pasco",
        "region_tier": "pnw", "urban_rural": "urban", "lat": 46.2396, "lon": -119.0725,
        "population": 6540, "households": 1980, "poverty_rate": 26.7, "median_income": 46200,
        "snap_households": 620, "zero_vehicle_households": 295, "senior_pct": 10.4,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.76, "supermarkets_within_radius": 0,
        "corner_stores_count": 5, "snap_retailers_count": 2, "transit_score": 34,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "16027020401", "state_abbr": "ID", "state_name": "Idaho",
        "county_name": "Canyon", "community_name": "Caldwell / Canyon Valley",
        "region_tier": "pnw", "urban_rural": "urban", "lat": 43.6629, "lon": -116.6874,
        "population": 5890, "households": 1970, "poverty_rate": 24.5, "median_income": 46400,
        "snap_households": 525, "zero_vehicle_households": 268, "senior_pct": 12.7,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.64, "supermarkets_within_radius": 0,
        "corner_stores_count": 5, "snap_retailers_count": 2, "transit_score": 25,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "16005940000", "state_abbr": "ID", "state_name": "Idaho",
        "county_name": "Bannock", "community_name": "Fort Hall / North Pocatello",
        "region_tier": "pnw", "urban_rural": "rural", "lat": 43.0332, "lon": -112.4383,
        "population": 4180, "households": 1360, "poverty_rate": 28.6, "median_income": 40800,
        "snap_households": 430, "zero_vehicle_households": 188, "senior_pct": 14.2,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 15.6, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 16,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "16049960200", "state_abbr": "ID", "state_name": "Idaho",
        "county_name": "Idaho", "community_name": "Grangeville / Nez Perce Frontier",
        "region_tier": "pnw", "urban_rural": "frontier", "lat": 45.9265, "lon": -116.1224,
        "population": 2960, "households": 1280, "poverty_rate": 21.7, "median_income": 45200,
        "snap_households": 280, "zero_vehicle_households": 105, "senior_pct": 25.4,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 34.0, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 8,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "16079960300", "state_abbr": "ID", "state_name": "Idaho",
        "county_name": "Shoshone", "community_name": "Silver Valley / Kellogg (Fragile)",
        "region_tier": "pnw", "urban_rural": "rural", "lat": 47.5385, "lon": -116.1193,
        "population": 3420, "households": 1510, "poverty_rate": 23.4, "median_income": 43900,
        "snap_households": 360, "zero_vehicle_households": 195, "senior_pct": 23.1,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": False,
        "nearest_supermarket_miles": 7.1, "supermarkets_within_radius": 1,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 18,
        "climate_disruption_risk": "high",
    },

    # ================= NATIONWIDE US EXPANSION (14 TRACTS) =================
    {
        "tract_fips": "04001944201", "state_abbr": "AZ", "state_name": "Arizona",
        "county_name": "Apache", "community_name": "Chinle / Navajo Nation",
        "region_tier": "us_national", "urban_rural": "frontier", "lat": 36.1544, "lon": -109.5526,
        "population": 5120, "households": 1410, "poverty_rate": 38.4, "median_income": 32100,
        "snap_households": 590, "zero_vehicle_households": 310, "senior_pct": 14.8,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 42.6, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 6,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "35031943902", "state_abbr": "NM", "state_name": "New Mexico",
        "county_name": "McKinley", "community_name": "Gallup Rural / Crownpoint",
        "region_tier": "us_national", "urban_rural": "frontier", "lat": 35.6781, "lon": -108.1512,
        "population": 3980, "households": 1190, "poverty_rate": 36.2, "median_income": 33400,
        "snap_households": 480, "zero_vehicle_households": 245, "senior_pct": 15.1,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 38.5, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 7,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "06019000902", "state_abbr": "CA", "state_name": "California",
        "county_name": "Fresno", "community_name": "West Fresno / Central Valley",
        "region_tier": "us_national", "urban_rural": "urban", "lat": 36.7262, "lon": -119.8185,
        "population": 6740, "households": 2050, "poverty_rate": 37.5, "median_income": 35800,
        "snap_households": 830, "zero_vehicle_households": 490, "senior_pct": 11.7,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.88, "supermarkets_within_radius": 0,
        "corner_stores_count": 9, "snap_retailers_count": 2, "transit_score": 36,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "06025011900", "state_abbr": "CA", "state_name": "California",
        "county_name": "Imperial", "community_name": "Calexico / Imperial Valley",
        "region_tier": "us_national", "urban_rural": "rural", "lat": 32.6789, "lon": -115.4989,
        "population": 5380, "households": 1580, "poverty_rate": 29.8, "median_income": 40200,
        "snap_households": 540, "zero_vehicle_households": 265, "senior_pct": 16.4,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 13.4, "supermarkets_within_radius": 0,
        "corner_stores_count": 4, "snap_retailers_count": 2, "transit_score": 22,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "46102940800", "state_abbr": "SD", "state_name": "South Dakota",
        "county_name": "Oglala Lakota", "community_name": "Pine Ridge Reservation",
        "region_tier": "us_national", "urban_rural": "frontier", "lat": 43.0255, "lon": -102.5563,
        "population": 4510, "households": 1180, "poverty_rate": 46.2, "median_income": 27400,
        "snap_households": 620, "zero_vehicle_households": 290, "senior_pct": 10.6,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 45.0, "supermarkets_within_radius": 0,
        "corner_stores_count": 2, "snap_retailers_count": 1, "transit_score": 5,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "08031001500", "state_abbr": "CO", "state_name": "Colorado",
        "county_name": "Denver", "community_name": "Globeville / Elyria-Swansea (Fragile)",
        "region_tier": "us_national", "urban_rural": "urban", "lat": 39.7817, "lon": -104.9786,
        "population": 4890, "households": 1720, "poverty_rate": 26.8, "median_income": 47500,
        "snap_households": 465, "zero_vehicle_households": 310, "senior_pct": 12.3,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": False,
        "nearest_supermarket_miles": 0.89, "supermarkets_within_radius": 1,
        "corner_stores_count": 5, "snap_retailers_count": 2, "transit_score": 47,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "26163503600", "state_abbr": "MI", "state_name": "Michigan",
        "county_name": "Wayne", "community_name": "East Detroit / Osborn",
        "region_tier": "us_national", "urban_rural": "urban", "lat": 42.4295, "lon": -83.0056,
        "population": 5480, "households": 2090, "poverty_rate": 38.9, "median_income": 31800,
        "snap_households": 880, "zero_vehicle_households": 640, "senior_pct": 15.8,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 2.15, "supermarkets_within_radius": 0,
        "corner_stores_count": 11, "snap_retailers_count": 3, "transit_score": 44,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "17031681100", "state_abbr": "IL", "state_name": "Illinois",
        "county_name": "Cook", "community_name": "Chicago South Side / Englewood",
        "region_tier": "us_national", "urban_rural": "urban", "lat": 41.7753, "lon": -87.6416,
        "population": 5920, "households": 2310, "poverty_rate": 41.2, "median_income": 29900,
        "snap_households": 1020, "zero_vehicle_households": 860, "senior_pct": 16.2,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.92, "supermarkets_within_radius": 0,
        "corner_stores_count": 10, "snap_retailers_count": 3, "transit_score": 62,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "39035112301", "state_abbr": "OH", "state_name": "Ohio",
        "county_name": "Cuyahoga", "community_name": "East Cleveland / Hough",
        "region_tier": "us_national", "urban_rural": "urban", "lat": 41.5151, "lon": -81.6440,
        "population": 4620, "households": 2040, "poverty_rate": 39.6, "median_income": 28600,
        "snap_households": 890, "zero_vehicle_households": 740, "senior_pct": 17.5,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.84, "supermarkets_within_radius": 0,
        "corner_stores_count": 9, "snap_retailers_count": 2, "transit_score": 54,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "28083950600", "state_abbr": "MS", "state_name": "Mississippi",
        "county_name": "Leflore", "community_name": "Mississippi Delta / Greenwood",
        "region_tier": "us_national", "urban_rural": "rural", "lat": 33.5162, "lon": -90.1795,
        "population": 4380, "households": 1690, "poverty_rate": 42.1, "median_income": 27900,
        "snap_households": 730, "zero_vehicle_households": 385, "senior_pct": 16.9,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 16.8, "supermarkets_within_radius": 0,
        "corner_stores_count": 4, "snap_retailers_count": 1, "transit_score": 11,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "01047956800", "state_abbr": "AL", "state_name": "Alabama",
        "county_name": "Dallas", "community_name": "Selma / Alabama Black Belt",
        "region_tier": "us_national", "urban_rural": "rural", "lat": 32.4074, "lon": -87.0211,
        "population": 4120, "households": 1640, "poverty_rate": 39.8, "median_income": 29400,
        "snap_households": 670, "zero_vehicle_households": 340, "senior_pct": 18.4,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 14.2, "supermarkets_within_radius": 0,
        "corner_stores_count": 4, "snap_retailers_count": 1, "transit_score": 12,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "48201331400", "state_abbr": "TX", "state_name": "Texas",
        "county_name": "Harris", "community_name": "Houston Sunnyside",
        "region_tier": "us_national", "urban_rural": "urban", "lat": 29.6608, "lon": -95.3672,
        "population": 6350, "households": 2290, "poverty_rate": 35.4, "median_income": 34600,
        "snap_households": 815, "zero_vehicle_households": 510, "senior_pct": 15.9,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 2.08, "supermarkets_within_radius": 0,
        "corner_stores_count": 10, "snap_retailers_count": 2, "transit_score": 38,
        "climate_disruption_risk": "high",
    },
    {
        "tract_fips": "13121002500", "state_abbr": "GA", "state_name": "Georgia",
        "county_name": "Fulton", "community_name": "Westside Atlanta / Vine City",
        "region_tier": "us_national", "urban_rural": "urban", "lat": 33.7586, "lon": -84.4092,
        "population": 5140, "households": 2120, "poverty_rate": 36.8, "median_income": 33900,
        "snap_households": 770, "zero_vehicle_households": 690, "senior_pct": 14.6,
        "is_low_income": True, "is_food_desert_1_10": True, "is_food_desert_half_20": True,
        "nearest_supermarket_miles": 1.74, "supermarkets_within_radius": 0,
        "corner_stores_count": 8, "snap_retailers_count": 2, "transit_score": 61,
        "climate_disruption_risk": "moderate",
    },
    {
        "tract_fips": "36005009300", "state_abbr": "NY", "state_name": "New York",
        "county_name": "Bronx", "community_name": "South Bronx / Hunts Point (Fragile)",
        "region_tier": "us_national", "urban_rural": "urban", "lat": 40.8165, "lon": -73.8882,
        "population": 7820, "households": 2740, "poverty_rate": 37.9, "median_income": 34200,
        "snap_households": 1240, "zero_vehicle_households": 1960, "senior_pct": 12.2,
        "is_low_income": True, "is_food_desert_1_10": False, "is_food_desert_half_20": False,
        "nearest_supermarket_miles": 0.65, "supermarkets_within_radius": 1,
        "corner_stores_count": 14, "snap_retailers_count": 4, "transit_score": 84,
        "climate_disruption_risk": "moderate",
    },
]

SEED_TRACTS: list[dict[str, Any]] = [compute_scores(r) for r in RAW_TRACTS]


SEED_RESOURCES: list[dict[str, Any]] = [
    # ================= OREGON RESOURCES =================
    {
        "resource_id": "or-pantry-snowcap", "name": "SnowCap Community Charities Pantry",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Multnomah",
        "city": "Portland", "zip_code": "97233", "address": "17805 SE Stark St, Portland, OR 97233",
        "lat": 45.5192, "lon": -122.4795, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Fri 10am-2pm; Mon & Wed 6pm-8pm", "languages": "English, Spanish, Russian, Somali",
        "notes": "Free groceries for East Multnomah County; TriMet Line 20 & MAX Blue Line access.",
    },
    {
        "resource_id": "or-mkt-rockwood", "name": "Rockwood Market Hall Community Market",
        "resource_type": "farmers_market", "state_abbr": "OR", "county_name": "Multnomah",
        "city": "Gresham", "zip_code": "97233", "address": "458 SE 185th Ave, Portland, OR 97233",
        "lat": 45.5204, "lon": -122.4730, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Tue-Sun 10am-7pm", "languages": "English, Spanish, Vietnamese",
        "notes": "Matches up to $20/day SNAP via Oregon Double Up Food Bucks; right on MAX Blue Line.",
    },
    {
        "resource_id": "or-corner-rockwood-01", "name": "Stark St Neighborhood Corner Mart",
        "resource_type": "corner_store_candidate", "state_abbr": "OR", "county_name": "Multnomah",
        "city": "Portland", "zip_code": "97233", "address": "16820 SE Stark St, Portland, OR 97233",
        "lat": 45.5189, "lon": -122.4901, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": False, "transit_accessible": True,
        "hours": "Daily 7am-10pm", "languages": "English, Spanish",
        "notes": "High-priority corner store upgrade candidate: needs SNAP EBT terminal + cold produce cooler.",
    },
    {
        "resource_id": "or-mkt-lents", "name": "Lents International Farmers Market",
        "resource_type": "farmers_market", "state_abbr": "OR", "county_name": "Multnomah",
        "city": "Portland", "zip_code": "97266", "address": "SE 91st Ave & Foster Rd, Portland, OR 97266",
        "lat": 45.4796, "lon": -122.5698, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Sundays 9am-2pm (Jun-Nov)", "languages": "English, Spanish, Hmong, Russian",
        "notes": "Culturally specific fresh produce + Double Up Food Bucks + WIC Farm Direct.",
    },
    {
        "resource_id": "or-pantry-ofb-se", "name": "Oregon Food Bank SE Community Hub",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Multnomah",
        "city": "Portland", "zip_code": "97211", "address": "7900 NE 33rd Dr, Portland, OR 97211",
        "lat": 45.5798, "lon": -122.6311, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Fri 9am-4pm; Free Food Market 2nd Tue", "languages": "English, Spanish, Russian, Arabic",
        "notes": "Regional distribution hub & community produce market; no ID required.",
    },
    {
        "resource_id": "or-corner-lents-01", "name": "Powellhurst Quick Stop & Groceries",
        "resource_type": "corner_store_candidate", "state_abbr": "OR", "county_name": "Multnomah",
        "city": "Portland", "zip_code": "97236", "address": "12410 SE Powell Blvd, Portland, OR 97236",
        "lat": 45.4972, "lon": -122.5356, "accepts_snap": True, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": False, "transit_accessible": True,
        "hours": "Daily 6am-11pm", "languages": "English, Spanish",
        "notes": "Accepts SNAP but carries zero fresh produce; strong HFFI cold-case upgrade candidate.",
    },
    {
        "resource_id": "or-pantry-salem", "name": "Marion Polk Food Share Pantry",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Marion",
        "city": "Salem", "zip_code": "97305", "address": "1660 Salem Industrial Dr NE, Salem, OR 97301",
        "lat": 44.9614, "lon": -123.0124, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Fri 8:30am-4:30pm", "languages": "English, Spanish",
        "notes": "Serves North Salem & Lancaster Corridor; Cherriots Bus Route 11 access.",
    },
    {
        "resource_id": "or-mkt-salem", "name": "Salem Saturday Market (Double Up)",
        "resource_type": "farmers_market", "state_abbr": "OR", "county_name": "Marion",
        "city": "Salem", "zip_code": "97301", "address": "865 Marion St NE, Salem, OR 97301",
        "lat": 44.9462, "lon": -123.0308, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Saturdays 9am-2pm (Apr-Oct)", "languages": "English, Spanish",
        "notes": "SNAP + $20 Double Up Food Bucks produce match.",
    },
    {
        "resource_id": "or-pantry-lane", "name": "FOOD for Lane County — Bethel Pantry",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Lane",
        "city": "Eugene", "zip_code": "97402", "address": "770 Bailey Hill Rd, Eugene, OR 97402",
        "lat": 44.0512, "lon": -123.1518, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Fri 9am-4pm; Mobile Pantry Thu 3pm-5pm", "languages": "English, Spanish",
        "notes": "Fresh local farm produce & mobile pantry routes across West Eugene.",
    },
    {
        "resource_id": "or-pantry-medford", "name": "ACCESS Food Share — Medford & Phoenix",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Jackson",
        "city": "Medford", "zip_code": "97501", "address": "3630 Aviation Way, Medford, OR 97504",
        "lat": 42.3621, "lon": -122.8615, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Fri 8am-4:30pm", "languages": "English, Spanish",
        "notes": "Regional Rogue Valley hub supporting Almeda fire recovery households.",
    },
    {
        "resource_id": "or-pantry-malheur", "name": "Malheur County Community Pantry (Ontario/Nyssa)",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Malheur",
        "city": "Nyssa", "zip_code": "97913", "address": "302 Main St, Nyssa, OR 97913",
        "lat": 43.8765, "lon": -116.9949, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Tue & Thu 10am-2pm; 2nd Sat 9am-12pm", "languages": "English, Spanish",
        "notes": "Serves frontier agricultural families in Nyssa, Adrian, and Vale.",
    },
    {
        "resource_id": "or-corner-malheur-01", "name": "Nyssa Highway 20 Country Market",
        "resource_type": "corner_store_candidate", "state_abbr": "OR", "county_name": "Malheur",
        "city": "Nyssa", "zip_code": "97913", "address": "115 Good Ave, Nyssa, OR 97913",
        "lat": 43.8780, "lon": -117.0038, "accepts_snap": True, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": False, "transit_accessible": False,
        "hours": "Daily 7am-9pm", "languages": "English, Spanish",
        "notes": "Rural cold-storage upgrade candidate to stock fresh produce & WIC dairy.",
    },
    {
        "resource_id": "or-pantry-harney", "name": "Harney County Senior & Community Food Pantry",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Harney",
        "city": "Burns", "zip_code": "97720", "address": "17 S Alder Ave, Burns, OR 97720",
        "lat": 43.5868, "lon": -119.0548, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Wed & Fri 1pm-4pm", "languages": "English",
        "notes": "Critical frontier lifeline for Burns, Hines, and Burns Paiute Tribe.",
    },
    {
        "resource_id": "or-pantry-klamath", "name": "Klamath-Lake Counties Food Bank",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Klamath",
        "city": "Klamath Falls", "zip_code": "97603", "address": "3231 Maywood Dr, Klamath Falls, OR 97603",
        "lat": 42.2015, "lon": -121.7490, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Thu 9am-3pm; Chiloquin Mobile Drop 1st & 3rd Wed", "languages": "English, Spanish",
        "notes": "Covers Klamath Basin & Lake County with mobile cold-truck routes.",
    },
    {
        "resource_id": "or-pantry-warmsprings", "name": "Warm Springs Community Action Food Hub",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Jefferson",
        "city": "Warm Springs", "zip_code": "97761", "address": "1136 Paiute Ave, Warm Springs, OR 97761",
        "lat": 44.7641, "lon": -121.2649, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Tue-Fri 10am-4pm", "languages": "English",
        "notes": "Tribal food sovereignty pantry + seasonal mobile produce box.",
    },
    {
        "resource_id": "or-pantry-cavejunction", "name": "Illinois Valley Family Coalition Food Pantry",
        "resource_type": "food_pantry", "state_abbr": "OR", "county_name": "Josephine",
        "city": "Cave Junction", "zip_code": "97523", "address": "535 E River St, Cave Junction, OR 97523",
        "lat": 42.1640, "lon": -123.6435, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Tue & Thu 10am-2pm", "languages": "English, Spanish",
        "notes": "Rural food pantry + wildfire smoke emergency shelf-stable boxes.",
    },
    {
        "resource_id": "or-grocer-gresham-anchor", "name": "East Gresham Community Grocer (Sole Anchor)",
        "resource_type": "supermarket", "state_abbr": "OR", "county_name": "Multnomah",
        "city": "Gresham", "zip_code": "97080", "address": "2440 E Powell Blvd, Gresham, OR 97080",
        "lat": 45.5008, "lon": -122.4085, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Daily 7am-10pm", "languages": "English, Spanish",
        "notes": "Single anchor supermarket serving East Gresham tract; closure creates instant desert.",
    },
    {
        "resource_id": "or-grocer-coos", "name": "Coos Bay South Coast Co-op Market",
        "resource_type": "snap_grocer", "state_abbr": "OR", "county_name": "Coos",
        "city": "Coos Bay", "zip_code": "97420", "address": "240 S Broadway, Coos Bay, OR 97420",
        "lat": 43.3645, "lon": -124.2136, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Daily 8am-8pm", "languages": "English, Spanish",
        "notes": "Participates in Oregon Double Up Food Bucks for SNAP shoppers.",
    },

    # ================= PNW RESOURCES (WA & ID) =================
    {
        "resource_id": "wa-pantry-tacoma", "name": "Emergency Food Network — Hilltop Pantry",
        "resource_type": "food_pantry", "state_abbr": "WA", "county_name": "Pierce",
        "city": "Tacoma", "zip_code": "98405", "address": "1114 S M St, Tacoma, WA 98405",
        "lat": 47.2512, "lon": -122.4518, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Tue, Thu, Sat 10am-2pm", "languages": "English, Spanish, Vietnamese, Khmer",
        "notes": "Pierce Transit & Link Light Rail accessible; fresh Mother Earth Farm produce.",
    },
    {
        "resource_id": "wa-mkt-tacoma", "name": "Eastside & Hilltop Tacoma Farmers Market",
        "resource_type": "farmers_market", "state_abbr": "WA", "county_name": "Pierce",
        "city": "Tacoma", "zip_code": "98404", "address": "3500 McKinley Ave, Tacoma, WA 98404",
        "lat": 47.2279, "lon": -122.4220, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Tuesdays 3pm-7pm (Jun-Sep)", "languages": "English, Spanish",
        "notes": "WA SNAP Market Match up to $25/day for fresh fruits & vegetables.",
    },
    {
        "resource_id": "wa-corner-tacoma-01", "name": "South Tacoma Way Express Mart",
        "resource_type": "corner_store_candidate", "state_abbr": "WA", "county_name": "Pierce",
        "city": "Tacoma", "zip_code": "98409", "address": "5412 S Tacoma Way, Tacoma, WA 98409",
        "lat": 47.2098, "lon": -122.4820, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": False, "transit_accessible": True,
        "hours": "Daily 6am-11pm", "languages": "English, Spanish",
        "notes": "Corner store candidate for WA Healthy Retail SNAP + produce cooler grant.",
    },
    {
        "resource_id": "wa-pantry-skyway", "name": "Rainier Valley Food Bank — Skyway Mobile",
        "resource_type": "food_pantry", "state_abbr": "WA", "county_name": "King",
        "city": "Seattle", "zip_code": "98178", "address": "12610 76th Ave S, Seattle, WA 98178",
        "lat": 47.4901, "lon": -122.2410, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Wed & Sat 9:30am-2pm", "languages": "English, Spanish, Somali, Vietnamese, Cantonese",
        "notes": "Home delivery available for zero-vehicle seniors in Skyway.",
    },
    {
        "resource_id": "wa-pantry-yakima", "name": "Northwest Harvest — Yakima SODO Food Hub",
        "resource_type": "food_pantry", "state_abbr": "WA", "county_name": "Yakima",
        "city": "Yakima", "zip_code": "98901", "address": "2211 S 1st St, Yakima, WA 98903",
        "lat": 46.5720, "lon": -120.4910, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Fri 9am-3pm", "languages": "English, Spanish",
        "notes": "Distributes Yakima Valley fresh produce to East Yakima & Toppenish.",
    },
    {
        "resource_id": "wa-pantry-spokane", "name": "Second Harvest — Hillyard Mobile Market",
        "resource_type": "food_pantry", "state_abbr": "WA", "county_name": "Spokane",
        "city": "Spokane", "zip_code": "99207", "address": "4916 N Market St, Spokane, WA 99217",
        "lat": 47.7024, "lon": -117.3638, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Wed 11am-2pm & Fri 10am-1pm", "languages": "English, Spanish, Russian",
        "notes": "Free mobile fresh-food market on STA Bus Route 28.",
    },
    {
        "resource_id": "wa-pantry-omak", "name": "Okanogan County Community Action Food Bank",
        "resource_type": "food_pantry", "state_abbr": "WA", "county_name": "Okanogan",
        "city": "Omak", "zip_code": "98841", "address": "424 2nd Ave S, Okanogan, WA 98840",
        "lat": 48.3665, "lon": -119.5830, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Tue & Thu 9am-1pm", "languages": "English, Spanish",
        "notes": "Serves Omak, Okanogan, and Colville Reservation communities.",
    },
    {
        "resource_id": "id-pantry-caldwell", "name": "The Idaho Foodbank — Canyon County Pantry",
        "resource_type": "food_pantry", "state_abbr": "ID", "county_name": "Canyon",
        "city": "Caldwell", "zip_code": "83605", "address": "215 N 10th Ave, Caldwell, ID 83605",
        "lat": 43.6695, "lon": -116.6838, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon, Wed, Fri 10am-3pm", "languages": "English, Spanish",
        "notes": "Includes bilingual nutrition & SNAP enrollment assistance.",
    },
    {
        "resource_id": "id-pantry-forthall", "name": "Shoshone-Bannock Food Distribution Center",
        "resource_type": "food_pantry", "state_abbr": "ID", "county_name": "Bannock",
        "city": "Fort Hall", "zip_code": "83203", "address": "85 W Agency Rd, Fort Hall, ID 83203",
        "lat": 43.0318, "lon": -112.4412, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Mon-Fri 8am-4:30pm", "languages": "English",
        "notes": "FDPIR tribal food distribution + mobile elder delivery.",
    },

    # ================= NATIONWIDE US RESOURCES =================
    {
        "resource_id": "az-pantry-chinle", "name": "Navajo Nation Chinle Community Food Hub",
        "resource_type": "food_pantry", "state_abbr": "AZ", "county_name": "Apache",
        "city": "Chinle", "zip_code": "86503", "address": "US-191 & Route 7, Chinle, AZ 86503",
        "lat": 36.1538, "lon": -109.5562, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Mon-Fri 9am-4pm", "languages": "English, Navajo",
        "notes": "Supports Navajo Fruit & Vegetable Prescription (FVRx) vouchers.",
    },
    {
        "resource_id": "ca-pantry-fresno", "name": "Central California Food Bank — West Fresno",
        "resource_type": "food_pantry", "state_abbr": "CA", "county_name": "Fresno",
        "city": "Fresno", "zip_code": "93706", "address": "4010 E Amendola Dr, Fresno, CA 93725",
        "lat": 36.7185, "lon": -119.7980, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Tue-Sat 8am-1pm", "languages": "English, Spanish, Hmong",
        "notes": "Neighborhood fresh produce mobile distribution in West Fresno.",
    },
    {
        "resource_id": "ca-corner-fresno-01", "name": "Kearney Blvd Neighborhood Tienda",
        "resource_type": "corner_store_candidate", "state_abbr": "CA", "county_name": "Fresno",
        "city": "Fresno", "zip_code": "93706", "address": "1420 W Kearney Blvd, Fresno, CA 93706",
        "lat": 36.7295, "lon": -119.8240, "accepts_snap": True, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": False, "transit_accessible": True,
        "hours": "Daily 7am-10pm", "languages": "English, Spanish",
        "notes": "CalFresh Market Match + healthy cooler expansion candidate.",
    },
    {
        "resource_id": "mi-pantry-detroit", "name": "Gleaners Community Food Bank — East Detroit",
        "resource_type": "food_pantry", "state_abbr": "MI", "county_name": "Wayne",
        "city": "Detroit", "zip_code": "48205", "address": "2131 Beaufait St, Detroit, MI 48207",
        "lat": 42.4182, "lon": -83.0095, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Sat 9am-3pm", "languages": "English, Spanish, Arabic",
        "notes": "Partners with Eastern Market Double Up Food Bucks mobile trucks.",
    },
    {
        "resource_id": "mi-mkt-detroit", "name": "Eastern Market — Osborn Mobile Produce",
        "resource_type": "farmers_market", "state_abbr": "MI", "county_name": "Wayne",
        "city": "Detroit", "zip_code": "48205", "address": "13400 McNichols Rd, Detroit, MI 48205",
        "lat": 42.4310, "lon": -82.9990, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Thu 11am-3pm; Sat 9am-2pm", "languages": "English",
        "notes": "Michigan Double Up Food Bucks 1:1 produce match up to $20/day.",
    },
    {
        "resource_id": "il-pantry-englewood", "name": "Greater Chicago Food Depository — Englewood",
        "resource_type": "food_pantry", "state_abbr": "IL", "county_name": "Cook",
        "city": "Chicago", "zip_code": "60621", "address": "6420 S Halsted St, Chicago, IL 60621",
        "lat": 41.7772, "lon": -87.6448, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Tue, Thu, Sat 9am-1pm", "languages": "English, Spanish",
        "notes": "CTA Green Line & Bus 8 accessible; Link Match produce coupons.",
    },
    {
        "resource_id": "ms-pantry-greenwood", "name": "Mississippi Food Network — Delta Hub",
        "resource_type": "food_pantry", "state_abbr": "MS", "county_name": "Leflore",
        "city": "Greenwood", "zip_code": "38930", "address": "410 Main St, Greenwood, MS 38930",
        "lat": 33.5180, "lon": -90.1812, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Tue & Thu 9am-2pm", "languages": "English",
        "notes": "Mobile rural pantry serving Leflore & Sunflower counties.",
    },
    {
        "resource_id": "tx-pantry-sunnyside", "name": "Houston Food Bank — Sunnyside Community Hub",
        "resource_type": "food_pantry", "state_abbr": "TX", "county_name": "Harris",
        "city": "Houston", "zip_code": "77051", "address": "4605 Wilmington St, Houston, TX 77051",
        "lat": 29.6625, "lon": -95.3620, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Mon-Fri 9am-3pm; Sat 8am-12pm", "languages": "English, Spanish",
        "notes": "METRO Bus 54 accessible; Food for Change produce market.",
    },
    {
        "resource_id": "ga-pantry-atlanta", "name": "Atlanta Community Food Bank — Westside Hub",
        "resource_type": "food_pantry", "state_abbr": "GA", "county_name": "Fulton",
        "city": "Atlanta", "zip_code": "30314", "address": "600 Vine St NW, Atlanta, GA 30314",
        "lat": 33.7595, "lon": -84.4121, "accepts_snap": False, "accepts_wic": False,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Tue-Fri 10am-3pm", "languages": "English, Spanish",
        "notes": "MARTA Vine City Station walkable; Georgia Fresh For Less partner.",
    },
    {
        "resource_id": "sd-pantry-pineridge", "name": "Oglala Lakota Food Sovereignty Hub",
        "resource_type": "food_pantry", "state_abbr": "SD", "county_name": "Oglala Lakota",
        "city": "Pine Ridge", "zip_code": "57770", "address": "US-18 Main Hub, Pine Ridge, SD 57770",
        "lat": 43.0268, "lon": -102.5591, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": False, "has_fresh_produce": True, "transit_accessible": False,
        "hours": "Mon-Fri 9am-4pm", "languages": "English, Lakota",
        "notes": "FDPIR + mobile produce boxes across Pine Ridge districts.",
    },
    {
        "resource_id": "ny-mkt-bronx", "name": "Hunts Point Greenmarket (Health Bucks)",
        "resource_type": "farmers_market", "state_abbr": "NY", "county_name": "Bronx",
        "city": "Bronx", "zip_code": "10474", "address": "Hunts Point Ave & Spofford Ave, Bronx, NY 10474",
        "lat": 40.8172, "lon": -73.8895, "accepts_snap": True, "accepts_wic": True,
        "double_up_food_bucks": True, "has_fresh_produce": True, "transit_accessible": True,
        "hours": "Wednesdays 8am-3pm (Jul-Nov)", "languages": "English, Spanish",
        "notes": "NYC Health Bucks ($2 bonus per $2 SNAP spent); 6 train Hunts Point Ave.",
    },
]
