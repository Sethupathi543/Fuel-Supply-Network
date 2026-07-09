from flask import (
    Blueprint,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

import agent_db as adb
import database as db

agent_bp = Blueprint("agent", __name__, url_prefix="/agent")


def _clear_customer_session() -> None:
    for key in (
        "user_id",
        "user_name",
        "location_granted",
        "user_latitude",
        "user_longitude",
    ):
        session.pop(key, None)


def _clear_agent_session() -> None:
    for key in (
        "agent_id",
        "agent_name",
        "agent_location_granted",
        "agent_latitude",
        "agent_longitude",
    ):
        session.pop(key, None)


def agent_login_required():
    if "agent_id" not in session:
        return redirect(url_for("agent.login"))
    return None


def agent_location_granted() -> bool:
    return bool(session.get("agent_location_granted"))


def agent_location_required():
    if not agent_location_granted():
        return redirect(url_for("agent.enable_location"))
    return None


def agent_full_access():
    guard = agent_login_required()
    if guard:
        return guard
    return agent_location_required()


def apply_agent_location(lat: float, lng: float) -> None:
    session["agent_latitude"] = lat
    session["agent_longitude"] = lng
    session["agent_location_granted"] = True
    adb.save_agent_location(session["agent_id"], lat, lng)


def load_agent_location_from_db() -> bool:
    agent_id = session.get("agent_id")
    if not agent_id:
        return False
    loc = adb.get_agent_location(agent_id)
    if loc is None:
        session.pop("agent_location_granted", None)
        session.pop("agent_latitude", None)
        session.pop("agent_longitude", None)
        return False
    apply_agent_location(loc[0], loc[1])
    return True


@agent_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            return render_template(
                "agent/login.html", error="Enter your name to continue."
            )
        _clear_customer_session()
        agent_id = adb.get_or_create_agent(name)
        session["agent_id"] = agent_id
        session["agent_name"] = name
        load_agent_location_from_db()
        if agent_location_granted():
            return redirect(url_for("agent.dashboard"), code=303)
        return redirect(url_for("agent.enable_location"), code=303)
    if "agent_id" in session:
        if agent_location_granted():
            return redirect(url_for("agent.dashboard"))
        return redirect(url_for("agent.enable_location"))
    return render_template("agent/login.html")


@agent_bp.route("/logout")
def logout():
    _clear_agent_session()
    return redirect(url_for("portal"))


@agent_bp.route("/location")
def enable_location():
    guard = agent_login_required()
    if guard:
        return guard
    if agent_location_granted():
        return redirect(url_for("agent.dashboard"))

    demo_lat, demo_lng = db.get_demo_location()
    fb = db.get_fallback_location()
    return render_template(
        "agent/location.html",
        agent_name=session.get("agent_name"),
        demo_lat=demo_lat,
        demo_lng=demo_lng,
        fallback_location_name=fb["name"],
        fallback_lat=fb["latitude"],
        fallback_lng=fb["longitude"],
        current_lat=session.get("agent_latitude"),
        current_lng=session.get("agent_longitude"),
    )


@agent_bp.route("/api/location", methods=["POST"])
def api_location():
    if "agent_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    data = request.get_json(silent=True) or {}
    try:
        lat = float(data.get("latitude"))
        lng = float(data.get("longitude"))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid coordinates"}), 400
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return jsonify({"error": "Coordinates out of range"}), 400
    apply_agent_location(lat, lng)
    return jsonify({"ok": True, "latitude": lat, "longitude": lng})


@agent_bp.route("/dashboard")
def dashboard():
    guard = agent_full_access()
    if guard:
        return guard
    active = adb.get_agent_active_orders(session["agent_id"])
    available = adb.get_available_orders(
        session["agent_latitude"], session["agent_longitude"]
    )
    return render_template(
        "agent/dashboard.html",
        agent_name=session["agent_name"],
        active_count=len(active),
        available_count=len(available),
        active_orders=active[:5],
    )


@agent_bp.route("/orders")
def orders():
    guard = agent_full_access()
    if guard:
        return guard
    available = adb.get_available_orders(
        session["agent_latitude"], session["agent_longitude"]
    )
    return render_template(
        "agent/orders.html",
        orders=available,
        agent_lat=session["agent_latitude"],
        agent_lng=session["agent_longitude"],
    )


@agent_bp.route("/deliveries")
def deliveries():
    guard = agent_full_access()
    if guard:
        return guard
    active = adb.get_agent_active_orders(session["agent_id"])
    return render_template("agent/deliveries.html", orders=active)


@agent_bp.route("/orders/<int:order_id>")
def order_detail(order_id: int):
    guard = agent_full_access()
    if guard:
        return guard
    order = adb.get_order(order_id)
    if order is None:
        return render_template("error.html", message="Order not found."), 404

    agent_id = session["agent_id"]
    can_accept = (
        order["status"] == adb.ORDER_STATUS_CREATED
        and order["delivery_agent_id"] is None
    )
    is_mine = order["delivery_agent_id"] == agent_id
    can_pickup = is_mine and order["status"] == adb.ORDER_STATUS_ACCEPTED
    can_deliver = is_mine and order["status"] == adb.ORDER_STATUS_PICKED_UP

    if order["status"] == adb.ORDER_STATUS_CREATED and order["delivery_agent_id"] is None:
        order["distance_to_customer_km"] = round(
            db.haversine_km(
                session["agent_latitude"],
                session["agent_longitude"],
                order["user_latitude"],
                order["user_longitude"],
            ),
            2,
        )

    can_track = is_mine and order["status"] in (
        adb.ORDER_STATUS_ACCEPTED,
        adb.ORDER_STATUS_PICKED_UP,
    )

    return render_template(
        "agent/order_detail.html",
        order=order,
        can_accept=can_accept,
        can_pickup=can_pickup,
        can_deliver=can_deliver,
        is_mine=is_mine,
        can_track=can_track,
    )


@agent_bp.route("/orders/<int:order_id>/track")
def track_order(order_id: int):
    guard = agent_full_access()
    if guard:
        return guard

    order = adb.get_order(order_id)
    if order is None:
        return render_template("error.html", message="Order not found."), 404

    agent_id = session["agent_id"]
    if order["delivery_agent_id"] != agent_id:
        return render_template("error.html", message="This is not your order."), 403

    if order["status"] not in (
        adb.ORDER_STATUS_ACCEPTED,
        adb.ORDER_STATUS_PICKED_UP,
    ):
        return render_template(
            "error.html",
            message="Tracking is available after you accept and before delivery is complete.",
        ), 400

    return render_template(
        "agent/track.html",
        order=order,
        agent_lat=session["agent_latitude"],
        agent_lng=session["agent_longitude"],
    )


@agent_bp.route("/orders/<int:order_id>/accept", methods=["POST"])
def accept_order(order_id: int):
    guard = agent_full_access()
    if guard:
        return guard
    if adb.accept_order(order_id, session["agent_id"]):
        return redirect(url_for("agent.order_detail", order_id=order_id), code=303)
    return render_template("error.html", message="Could not accept this order."), 400


@agent_bp.route("/orders/<int:order_id>/pickup", methods=["POST"])
def pickup_order(order_id: int):
    guard = agent_full_access()
    if guard:
        return guard
    if adb.mark_picked_up(order_id, session["agent_id"]):
        return redirect(url_for("agent.order_detail", order_id=order_id), code=303)
    return render_template("error.html", message="Could not mark as picked up."), 400


@agent_bp.route("/orders/<int:order_id>/deliver", methods=["POST"])
def deliver_order(order_id: int):
    guard = agent_full_access()
    if guard:
        return guard
    if adb.mark_delivered(order_id, session["agent_id"]):
        return redirect(url_for("agent.dashboard"), code=303)
    return render_template("error.html", message="Could not mark as delivered."), 400
