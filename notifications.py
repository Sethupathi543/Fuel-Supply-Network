"""In-app notifications for customers (shown in browser + optional push)."""

from datetime import datetime, timezone

from database import get_connection

NOTIFY_ORDER_ACCEPTED = "order_accepted"
NOTIFY_ORDER_PICKED_UP = "order_picked_up"
NOTIFY_ORDER_DELIVERED = "order_delivered"


def migrate_notifications_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            order_id INTEGER,
            message TEXT NOT NULL,
            notification_type TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
        """
    )


def create_notification(
    user_id: int,
    message: str,
    notification_type: str,
    order_id: int | None = None,
) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO notifications (
                user_id, order_id, message, notification_type, is_read, created_at
            ) VALUES (?, ?, ?, ?, 0, ?)
            """,
            (user_id, order_id, message, notification_type, now),
        )
        return cursor.lastrowid


def get_unread_notifications(user_id: int, limit: int = 20) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, order_id, message, notification_type, created_at
            FROM notifications
            WHERE user_id = ? AND is_read = 0
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_all_read(user_id: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0",
            (user_id,),
        )


def mark_read(user_id: int, notification_ids: list[int]) -> None:
    if not notification_ids:
        return
    placeholders = ",".join("?" * len(notification_ids))
    with get_connection() as conn:
        conn.execute(
            f"""
            UPDATE notifications SET is_read = 1
            WHERE user_id = ? AND id IN ({placeholders})
            """,
            (user_id, *notification_ids),
        )


def get_agent_name(agent_id: int) -> str:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT name FROM delivery_agents WHERE id = ?", (agent_id,)
        ).fetchone()
    return row["name"] if row else "Delivery partner"


def notify_order_accepted(order_id: int, agent_id: int) -> None:
    from agent_db import get_order

    order = get_order(order_id)
    if not order:
        return
    agent_name = get_agent_name(agent_id)
    phone_hint = ""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT phone FROM users WHERE id = ?", (order["user_id"],)
        ).fetchone()
    if row and row["phone"]:
        phone_hint = f" (registered mobile ending {row['phone'][-4:]})"
    message = (
        f"Order #{order_id} accepted by {agent_name}. "
        f"A delivery partner is assigned{phone_hint}."
    )
    create_notification(
        order["user_id"], message, NOTIFY_ORDER_ACCEPTED, order_id=order_id
    )


def notify_order_picked_up(order_id: int, agent_id: int) -> None:
    from agent_db import get_order

    order = get_order(order_id)
    if not order:
        return
    agent_name = get_agent_name(agent_id)
    message = (
        f"Order #{order_id}: fuel picked up by {agent_name}. "
        "Your delivery is on the way."
    )
    create_notification(
        order["user_id"], message, NOTIFY_ORDER_PICKED_UP, order_id=order_id
    )


def notify_order_delivered(order_id: int, agent_id: int) -> None:
    from agent_db import get_order

    order = get_order(order_id)
    if not order:
        return
    message = f"Order #{order_id} has been delivered. Thank you!"
    create_notification(
        order["user_id"], message, NOTIFY_ORDER_DELIVERED, order_id=order_id
    )
