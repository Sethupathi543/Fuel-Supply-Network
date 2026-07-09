"""Database operations for delivery agents and order fulfillment."""

from datetime import datetime, timezone

from database import get_connection, haversine_km

ORDER_STATUS_CREATED = "created"
ORDER_STATUS_ACCEPTED = "accepted"
ORDER_STATUS_PICKED_UP = "picked_up"
ORDER_STATUS_DELIVERED = "delivered"

STATUS_LABELS = {
    ORDER_STATUS_CREATED: "Waiting for partner",
    ORDER_STATUS_ACCEPTED: "Partner assigned",
    ORDER_STATUS_PICKED_UP: "Out for delivery",
    ORDER_STATUS_DELIVERED: "Delivered",
}


def migrate_agent_tables(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS delivery_agents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            latitude REAL,
            longitude REAL,
            created_at TEXT NOT NULL
        )
        """
    )
    columns = {row[1] for row in conn.execute("PRAGMA table_info(orders)").fetchall()}
    migrations = {
        "delivery_agent_id": "INTEGER",
        "bunk_latitude": "REAL",
        "bunk_longitude": "REAL",
        "accepted_at": "TEXT",
        "picked_up_at": "TEXT",
        "delivered_at": "TEXT",
    }
    for col, col_type in migrations.items():
        if col not in columns:
            conn.execute(f"ALTER TABLE orders ADD COLUMN {col} {col_type}")


def get_or_create_agent(name: str) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM delivery_agents WHERE name = ?", (name,)
        ).fetchone()
        if row:
            return row["id"]
        cursor = conn.execute(
            "INSERT INTO delivery_agents (name, created_at) VALUES (?, ?)",
            (name.strip(), now),
        )
        return cursor.lastrowid


def get_agent_location(agent_id: int) -> tuple[float, float] | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT latitude, longitude FROM delivery_agents WHERE id = ?",
            (agent_id,),
        ).fetchone()
    if row is None or row["latitude"] is None or row["longitude"] is None:
        return None
    return float(row["latitude"]), float(row["longitude"])


def save_agent_location(agent_id: int, latitude: float, longitude: float) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE delivery_agents SET latitude = ?, longitude = ? WHERE id = ?",
            (latitude, longitude, agent_id),
        )


def _order_row_to_dict(row) -> dict:
    order = dict(row)
    order["status_label"] = STATUS_LABELS.get(order["status"], order["status"])
    if order.get("user_latitude") is not None and order.get("user_longitude") is not None:
        if order.get("bunk_latitude") is not None:
            order["bunk_distance_km"] = round(
                haversine_km(
                    order["bunk_latitude"],
                    order["bunk_longitude"],
                    order["user_latitude"],
                    order["user_longitude"],
                ),
                2,
            )
    return order


def _fetch_orders_query(extra_where: str = "", params: tuple = ()) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT
                o.id, o.user_id, o.bunk_id, o.bunk_name,
                o.fuel_type, o.quantity_liters,
                o.user_latitude, o.user_longitude,
                o.bunk_latitude, o.bunk_longitude,
                o.status, o.created_at, o.delivery_agent_id,
                o.accepted_at, o.picked_up_at, o.delivered_at,
                u.name AS customer_name,
                u.phone AS customer_phone
            FROM orders o
            JOIN users u ON u.id = o.user_id
            {extra_where}
            ORDER BY o.created_at DESC
            """,
            params,
        ).fetchall()
    return [_order_row_to_dict(r) for r in rows]


def get_order(order_id: int) -> dict | None:
    orders = _fetch_orders_query("WHERE o.id = ?", (order_id,))
    return orders[0] if orders else None


def get_available_orders(
    agent_lat: float, agent_lng: float, max_distance_km: float = 25.0
) -> list[dict]:
    orders = _fetch_orders_query(
        "WHERE o.status = ? AND o.delivery_agent_id IS NULL",
        (ORDER_STATUS_CREATED,),
    )
    result = []
    for order in orders:
        dist_to_customer = haversine_km(
            agent_lat, agent_lng, order["user_latitude"], order["user_longitude"]
        )
        if dist_to_customer <= max_distance_km:
            order["distance_to_customer_km"] = round(dist_to_customer, 2)
            if order.get("bunk_latitude") is not None:
                order["distance_to_bunk_km"] = round(
                    haversine_km(
                        agent_lat,
                        agent_lng,
                        order["bunk_latitude"],
                        order["bunk_longitude"],
                    ),
                    2,
                )
            result.append(order)
    result.sort(key=lambda o: o["distance_to_customer_km"])
    return result


def get_agent_active_orders(agent_id: int) -> list[dict]:
    return _fetch_orders_query(
        "WHERE o.delivery_agent_id = ? AND o.status IN (?, ?)",
        (agent_id, ORDER_STATUS_ACCEPTED, ORDER_STATUS_PICKED_UP),
    )


def get_user_orders(user_id: int) -> list[dict]:
    return _fetch_orders_query("WHERE o.user_id = ?", (user_id,))


def accept_order(order_id: int, agent_id: int) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT status, delivery_agent_id FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if row is None or row["status"] != ORDER_STATUS_CREATED:
            return False
        if row["delivery_agent_id"] is not None:
            return False
        conn.execute(
            """
            UPDATE orders
            SET status = ?, delivery_agent_id = ?, accepted_at = ?
            WHERE id = ?
            """,
            (ORDER_STATUS_ACCEPTED, agent_id, now, order_id),
        )
    from notifications import notify_order_accepted

    notify_order_accepted(order_id, agent_id)
    return True


def mark_picked_up(order_id: int, agent_id: int) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT status, delivery_agent_id FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if row is None or row["delivery_agent_id"] != agent_id:
            return False
        if row["status"] != ORDER_STATUS_ACCEPTED:
            return False
        conn.execute(
            """
            UPDATE orders SET status = ?, picked_up_at = ? WHERE id = ?
            """,
            (ORDER_STATUS_PICKED_UP, now, order_id),
        )
    from notifications import notify_order_picked_up

    notify_order_picked_up(order_id, agent_id)
    return True


def mark_delivered(order_id: int, agent_id: int) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT status, delivery_agent_id FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if row is None or row["delivery_agent_id"] != agent_id:
            return False
        if row["status"] != ORDER_STATUS_PICKED_UP:
            return False
        conn.execute(
            """
            UPDATE orders SET status = ?, delivered_at = ? WHERE id = ?
            """,
            (ORDER_STATUS_DELIVERED, now, order_id),
        )
    from notifications import notify_order_delivered

    notify_order_delivered(order_id, agent_id)
    return True
