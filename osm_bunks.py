"""Fetch real petrol stations from OpenStreetMap near the user's location."""

import json
import urllib.error
import urllib.parse
import urllib.request

from database import get_connection, haversine_km

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "PetrolFuelSupplyNetwork/1.0"


def _element_coords(element: dict) -> tuple[float, float] | None:
    if element["type"] == "node":
        if "lat" in element and "lon" in element:
            return float(element["lat"]), float(element["lon"])
        return None
    if element["type"] == "way" and "center" in element:
        center = element["center"]
        return float(center["lat"]), float(center["lon"])
    return None


def _element_name(tags: dict) -> str:
    for key in ("name", "brand", "operator", "amenity", "shop"):
        value = tags.get(key)
        if value and str(value).strip():
            return str(value).strip()
    brand = tags.get("brand:wikidata") or tags.get("operator:wikidata")
    if brand:
        return str(brand)
    return "Petrol bunk"


def _element_osm_key(element: dict) -> str:
    return f"{element['type']}/{element['id']}"


def fetch_fuel_stations_from_osm(
    latitude: float, longitude: float, radius_km: float = 20.0
) -> list[dict]:
    radius_m = int(radius_km * 1000)
    # Same fuel-place types mapped on Google Maps / OpenStreetMap
    query = f"""
    [out:json][timeout:45];
    (
      node["amenity"="fuel"](around:{radius_m},{latitude},{longitude});
      way["amenity"="fuel"](around:{radius_m},{latitude},{longitude});
      node["amenity"="gas_station"](around:{radius_m},{latitude},{longitude});
      way["amenity"="gas_station"](around:{radius_m},{latitude},{longitude});
      node["shop"="fuel"](around:{radius_m},{latitude},{longitude});
      way["shop"="fuel"](around:{radius_m},{latitude},{longitude});
    );
    out center;
    """
    request = urllib.request.Request(
        OVERPASS_URL,
        data=f"data={urllib.parse.quote(query)}".encode("utf-8"),
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=35) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError, TimeoutError):
        return []

    stations: list[dict] = []
    seen_keys: set[str] = set()
    for element in payload.get("elements", []):
        coords = _element_coords(element)
        if coords is None:
            continue
        osm_key = _element_osm_key(element)
        if osm_key in seen_keys:
            continue
        seen_keys.add(osm_key)
        tags = element.get("tags") or {}
        lat, lng = coords
        stations.append(
            {
                "osm_id": osm_key,
                "name": _element_name(tags),
                "latitude": lat,
                "longitude": lng,
                "distance_km": round(
                    haversine_km(latitude, longitude, lat, lng), 2
                ),
            }
        )
    stations.sort(key=lambda s: s["distance_km"])
    return stations


def sync_petrol_bunks_near(
    user_lat: float, user_lng: float, search_radius_km: float = 20.0
) -> int:
    """
    Load petrol stations from OSM around the user's location into SQLite.
    Returns number of stations synced.
    """
    _migrate_bunk_source_columns()
    stations = fetch_fuel_stations_from_osm(user_lat, user_lng, search_radius_km)
    synced = 0
    with get_connection() as conn:
        for station in stations:
            existing = conn.execute(
                "SELECT id FROM petrol_bunks WHERE osm_id = ?",
                (station["osm_id"],),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE petrol_bunks
                    SET name = ?, latitude = ?, longitude = ?
                    WHERE osm_id = ?
                    """,
                    (
                        station["name"],
                        station["latitude"],
                        station["longitude"],
                        station["osm_id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO petrol_bunks (name, latitude, longitude, source, osm_id)
                    VALUES (?, ?, ?, 'osm', ?)
                    """,
                    (
                        station["name"],
                        station["latitude"],
                        station["longitude"],
                        station["osm_id"],
                    ),
                )
            synced += 1
    return synced


def _migrate_bunk_source_columns() -> None:
    with get_connection() as conn:
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(petrol_bunks)").fetchall()
        }
        if "source" not in columns:
            conn.execute(
                "ALTER TABLE petrol_bunks ADD COLUMN source TEXT DEFAULT 'manual'"
            )
        if "osm_id" not in columns:
            conn.execute("ALTER TABLE petrol_bunks ADD COLUMN osm_id TEXT")
