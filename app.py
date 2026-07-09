from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

import database as db
from agent_routes import agent_bp, _clear_agent_session

app = Flask(__name__)
app.register_blueprint(agent_bp)
app.secret_key = "change-this-in-production-use-env-variable"


@app.context_processor
def inject_fallback_location():
    fb = db.get_fallback_location()
    return {
        "fallback_location_name": fb["name"],
        "fallback_lat": fb["latitude"],
        "fallback_lng": fb["longitude"],
    }


@app.before_request
def ensure_db() -> None:
    if not getattr(app, "_db_ready", False):
        db.init_db()
        app._db_ready = True


@app.after_request
def prevent_stale_back_cache(response):
    if response.content_type and "text/html" in response.content_type:
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    return response


def login_required():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return None


def location_granted() -> bool:
    return bool(session.get("location_granted"))


def location_required():
    if not location_granted():
        return redirect(url_for("enable_location"))
    return None


def full_access_required():
    guard = login_required()
    if guard:
        return guard
    return location_required()


def apply_location_to_session(lat: float, lng: float) -> None:
    session["user_latitude"] = lat
    session["user_longitude"] = lng
    session["location_granted"] = True
    db.save_user_location(session["user_id"], lat, lng)


def load_user_location_from_db() -> bool:
    user_id = session.get("user_id")
    if not user_id:
        return False
    loc = db.get_user_location(user_id)
    if loc is None:
        session.pop("location_granted", None)
        session.pop("user_latitude", None)
        session.pop("user_longitude", None)
        return False
    apply_location_to_session(loc[0], loc[1])
    return True


def post_login_redirect():
    if location_granted():
        return redirect(url_for("home"), code=303)
    return redirect(url_for("enable_location"), code=303)


@app.route("/")
def portal():
    if "user_id" in session:
        return post_login_redirect()
    if "agent_id" in session:
        if session.get("agent_location_granted"):
            return redirect(url_for("agent.dashboard"))
        return redirect(url_for("agent.enable_location"))
    return render_template("portal.html")


@app.route("/customer")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return post_login_redirect()


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        if not name:
            return render_template(
                "login.html",
                error="Enter your name to continue.",
                name=name,
                phone=phone,
            )
        if not phone:
            return render_template(
                "login.html",
                error="Enter your mobile number for order alerts.",
                name=name,
                phone=phone,
            )
        try:
            user_id = db.get_or_create_user(name, phone)
        except ValueError:
            return render_template(
                "login.html",
                error="Enter a valid 10-digit mobile number (e.g. 9876543210).",
                name=name,
                phone=phone,
            )
        _clear_agent_session()
        session["user_id"] = user_id
        session["user_name"] = name
        session["user_phone"] = db.normalize_phone(phone)
        load_user_location_from_db()
        return post_login_redirect()
    if "user_id" in session:
        return post_login_redirect()
    return render_template("login.html")


@app.route("/location")
def enable_location():
    guard = login_required()
    if guard:
        return guard

    demo_lat, demo_lng = db.get_demo_location()
    updating = location_granted()
    current_lat = session.get("user_latitude")
    current_lng = session.get("user_longitude")
    return_to = request.args.get("next", "home")
    if return_to not in ("home", "nearby"):
        return_to = "home"

    return render_template(
        "enable_location.html",
        user_name=session.get("user_name"),
        demo_lat=demo_lat,
        demo_lng=demo_lng,
        updating=updating,
        current_lat=current_lat,
        current_lng=current_lng,
        return_to=return_to,
    )


@app.route("/api/location", methods=["POST"])
def api_save_location():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    data = request.get_json(silent=True) or {}
    try:
        lat = float(data.get("latitude"))
        lng = float(data.get("longitude"))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid coordinates"}), 400

    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return jsonify({"error": "Coordinates out of range"}), 400

    apply_location_to_session(lat, lng)
    synced = db.get_nearby_bunks(lat, lng, max_distance_km=15.0, sync_from_osm=True)
    return jsonify(
        {
            "ok": True,
            "latitude": lat,
            "longitude": lng,
            "bunks_found": len(synced),
        }
    )


@app.route("/api/fallback-location")
def api_fallback_location():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    return jsonify(db.get_fallback_location())


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("portal"))


@app.route("/home")
def home():
    guard = full_access_required()
    if guard:
        return guard
    return render_template(
        "home.html",
        user_name=session.get("user_name"),
        user_latitude=session["user_latitude"],
        user_longitude=session["user_longitude"],
    )


@app.route("/nearby")
def nearby():
    guard = full_access_required()
    if guard:
        return guard
    return render_template(
        "nearby.html",
        user_latitude=session["user_latitude"],
        user_longitude=session["user_longitude"],
    )


@app.route("/api/bunks/preview")
def api_bunks_preview():
    """Petrol bunks near a point for map display (logged-in customer)."""
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    try:
        lat = float(request.args.get("lat", ""))
        lng = float(request.args.get("lng", ""))
    except ValueError:
        return jsonify({"error": "Invalid coordinates"}), 400
    bunks = db.get_nearby_bunks(lat, lng, max_distance_km=20.0, sync_from_osm=True)
    return jsonify({"bunks": bunks})


@app.route("/api/nearby")
def api_nearby():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    if not location_granted():
        return jsonify({"error": "Location required"}), 403

    lat_arg = request.args.get("lat")
    lng_arg = request.args.get("lng")
    if lat_arg is not None and lng_arg is not None:
        try:
            lat = float(lat_arg)
            lng = float(lng_arg)
        except ValueError:
            return jsonify({"error": "Invalid latitude or longitude"}), 400
    else:
        lat = session["user_latitude"]
        lng = session["user_longitude"]

    bunks = db.get_nearby_bunks(lat, lng)
    return jsonify({"bunks": bunks, "user": {"latitude": lat, "longitude": lng}})


@app.route("/order/<int:bunk_id>", methods=["GET", "POST"])
def place_order(bunk_id: int):
    guard = full_access_required()
    if guard:
        return guard

    user_lat = session["user_latitude"]
    user_lng = session["user_longitude"]

    bunk = db.get_bunk(bunk_id)
    if bunk is None:
        return render_template("error.html", message="Petrol bunk not found."), 404

    if request.method == "POST":
        fuel_type = request.form.get("fuel_type", "petrol")
        if fuel_type not in ("petrol", "diesel"):
            fuel_type = "petrol"

        try:
            quantity = int(request.form.get("quantity_liters", ""))
        except ValueError:
            quantity = 0

        if quantity <= 0:
            return render_template(
                "place_order.html",
                bunk=bunk,
                error="Enter a valid quantity in liters.",
                fuel_type=fuel_type,
                quantity=quantity,
            )

        order_id = db.create_order(
            user_id=session["user_id"],
            bunk_id=bunk["id"],
            bunk_name=bunk["name"],
            fuel_type=fuel_type,
            quantity_liters=quantity,
            user_lat=user_lat,
            user_lng=user_lng,
        )
        return redirect(
            url_for("order_success", order_id=order_id, bunk_name=bunk["name"]),
            code=303,
        )

    return render_template(
        "place_order.html",
        bunk=bunk,
        fuel_type="petrol",
        quantity=5,
    )


@app.route("/order/success/<int:order_id>")
def order_success(order_id: int):
    guard = full_access_required()
    if guard:
        return guard
    bunk_name = request.args.get("bunk_name", "Petrol bunk")
    return render_template(
        "order_success.html",
        order_id=order_id,
        bunk_name=bunk_name,
    )


@app.route("/my-orders")
def my_orders():
    guard = full_access_required()
    if guard:
        return guard
    import agent_db as adb
    import notifications as notify

    orders = adb.get_user_orders(session["user_id"])
    alerts = notify.get_unread_notifications(session["user_id"])
    return render_template(
        "my_orders.html",
        orders=orders,
        alerts=alerts,
        user_phone=session.get("user_phone") or db.get_user_phone(session["user_id"]),
    )


@app.route("/api/notifications")
def api_notifications():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    import notifications as notify

    items = notify.get_unread_notifications(session["user_id"])
    return jsonify({"notifications": items})


@app.route("/api/notifications/read", methods=["POST"])
def api_notifications_read():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    import notifications as notify

    data = request.get_json(silent=True) or {}
    ids = data.get("ids")
    if ids:
        notify.mark_read(session["user_id"], [int(i) for i in ids])
    else:
        notify.mark_all_read(session["user_id"])
    return jsonify({"ok": True})


if __name__ == "__main__":
    db.init_db()
    print("Customer:  http://127.0.0.1:5000/")
    print("Agent:     http://127.0.0.1:5000/agent/login")
    print("LAN:       http://<your-ip>:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)
