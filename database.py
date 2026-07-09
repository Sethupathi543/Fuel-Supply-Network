import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "petrol_network.db"

# Fallback when GPS is unavailable (Mettur Main Road area, Bhavani, Tamil Nadu)
FALLBACK_LOCATION_NAME = "Mettur Main Road, Bhavani"
FALLBACK_LATITUDE = 11.4527483
FALLBACK_LONGITUDE = 77.6885590


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS petrol_bunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                bunk_id INTEGER NOT NULL,
                bunk_name TEXT NOT NULL,
                fuel_type TEXT NOT NULL,
                quantity_liters INTEGER NOT NULL,
                user_latitude REAL NOT NULL,
                user_longitude REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'created',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (bunk_id) REFERENCES petrol_bunks(id)
            );
            """
        )
        _migrate_user_location_columns(conn)
        _migrate_user_phone_column(conn)
        from agent_db import migrate_agent_tables
        from notifications import migrate_notifications_table

        migrate_agent_tables(conn)
        migrate_notifications_table(conn)
        _ensure_local_bunks(conn)


def _migrate_user_location_columns(conn: sqlite3.Connection) -> None:
    columns = {
        row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()
    }
    if "latitude" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN latitude REAL")
    if "longitude" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN longitude REAL")


def _migrate_user_phone_column(conn: sqlite3.Connection) -> None:
    columns = {
        row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()
    }
    if "phone" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN phone TEXT")


def normalize_phone(phone: str) -> str | None:
    digits = "".join(c for c in phone if c.isdigit())
    if len(digits) == 10:
        return digits
    if len(digits) == 12 and digits.startswith("91"):
        return digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        return digits[1:]
    return None


def get_or_create_user(name: str, phone: str) -> int:
    normalized = normalize_phone(phone)
    if not normalized:
        raise ValueError("invalid_phone")
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM users WHERE name = ?", (name,)).fetchone()
        if row:
            conn.execute(
                "UPDATE users SET phone = ? WHERE id = ?",
                (normalized, row["id"]),
            )
            return row["id"]
        cursor = conn.execute(
            "INSERT INTO users (name, phone, created_at) VALUES (?, ?, ?)",
            (name.strip(), normalized, now),
        )
        return cursor.lastrowid


def get_user_phone(user_id: int) -> str | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT phone FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    if row and row["phone"]:
        return str(row["phone"])
    return None


def get_fallback_location() -> dict[str, float | str]:
    return {
        "name": FALLBACK_LOCATION_NAME,
        "latitude": FALLBACK_LATITUDE,
        "longitude": FALLBACK_LONGITUDE,
    }


def _ensure_local_bunks(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM petrol_bunks").fetchone()[0]
    if count == 0:
        seed_bunks(conn)
        return
    row = conn.execute(
        "SELECT AVG(latitude) AS lat, AVG(longitude) AS lng FROM petrol_bunks"
    ).fetchone()
    if row["lat"] is None:
        return
    # Replace old Bangalore demo bunks with Bhavani area bunks
    if abs(float(row["lat"]) - 12.9716) < 0.05 and abs(float(row["lng"]) - 77.5946) < 0.05:
        conn.execute("DELETE FROM petrol_bunks")
        seed_bunks(conn)


def seed_bunks(conn: sqlite3.Connection) -> None:
    center_lat, center_lng = FALLBACK_LATITUDE, FALLBACK_LONGITUDE
    samples = [
        ("Bhavani Highway Fuel Station", center_lat + 0.008, center_lng + 0.006),
        ("Mettur Road Petrol Bunk", center_lat - 0.005, center_lng + 0.009),
        ("River View Fuels", center_lat + 0.012, center_lng - 0.007),
        ("Erode Road Pump Point", center_lat - 0.009, center_lng - 0.008),
        ("Bhavani Express Fuel Hub", center_lat + 0.015, center_lng + 0.011),
    ]
    conn.executemany(
        "INSERT INTO petrol_bunks (name, latitude, longitude) VALUES (?, ?, ?)",
        samples,
    )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def get_user_location(user_id: int) -> tuple[float, float] | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT latitude, longitude FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None or row["latitude"] is None or row["longitude"] is None:
        return None
    return float(row["latitude"]), float(row["longitude"])


def save_user_location(user_id: int, latitude: float, longitude: float) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET latitude = ?, longitude = ? WHERE id = ?",
            (latitude, longitude, user_id),
        )


def get_nearby_bunks(
    user_lat: float,
    user_lng: float,
    max_distance_km: float = 20.0,
    *,
    sync_from_osm: bool = True,
) -> list[dict]:
    """
    Return petrol bunks near the user's saved location.
    Syncs fuel stations from OpenStreetMap (same places as on Google Maps) into DB.
    """
    if sync_from_osm:
        from osm_bunks import sync_petrol_bunks_near

        sync_petrol_bunks_near(user_lat, user_lng, search_radius_km=25.0)

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, name, latitude, longitude, source FROM petrol_bunks"
        ).fetchall()

    bunks = []
    for row in rows:
        distance = haversine_km(user_lat, user_lng, row["latitude"], row["longitude"])
        if distance <= max_distance_km:
            bunks.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "latitude": row["latitude"],
                    "longitude": row["longitude"],
                    "distance_km": round(distance, 2),
                    "source": row["source"] or "manual",
                }
            )
    bunks.sort(key=lambda b: b["distance_km"])
    return bunks


def get_demo_location() -> tuple[float, float]:
    """Default / fallback coordinates (Mettur Main Road, Bhavani)."""
    return FALLBACK_LATITUDE, FALLBACK_LONGITUDE


def get_bunk(bunk_id: int) -> dict | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, name, latitude, longitude FROM petrol_bunks WHERE id = ?",
            (bunk_id,),
        ).fetchone()
    if row is None:
        return None
    return dict(row)


def create_order(
    user_id: int,
    bunk_id: int,
    bunk_name: str,
    fuel_type: str,
    quantity_liters: int,
    user_lat: float,
    user_lng: float,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    bunk = get_bunk(bunk_id)
    bunk_lat = bunk["latitude"] if bunk else None
    bunk_lng = bunk["longitude"] if bunk else None
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO orders (
                user_id, bunk_id, bunk_name, fuel_type, quantity_liters,
                user_latitude, user_longitude, bunk_latitude, bunk_longitude,
                status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'created', ?)
            """,
            (
                user_id,
                bunk_id,
                bunk_name,
                fuel_type,
                quantity_liters,
                user_lat,
                user_lng,
                bunk_lat,
                bunk_lng,
                now,
            ),
        )
        return cursor.lastrowid


