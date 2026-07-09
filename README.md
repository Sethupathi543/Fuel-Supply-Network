# Petrol Fuel Supply Network (Local Web App)

A local-network web app for on-demand petrol delivery — **customer app** + **delivery agent app** (Swiggy/Zomato style). Data is stored in **SQLite**. Maps use **OpenStreetMap + Leaflet**.

## Two apps in one server

| Role | URL | What they do |
|------|-----|----------------|
| **Customer** | `http://127.0.0.1:5000/` | Login → set location → find bunks → place order → track status |
| **Delivery agent** | `http://127.0.0.1:5000/agent/login` | Login → set location → see nearby orders → accept → pick up → deliver |

Open the home page and choose **Customer** or **Delivery agent**.

## Customer flow

1. Enter name and set location (GPS, map, or manual).
2. Find nearby petrol bunks (from OpenStreetMap near **your** location).
3. Place order (fuel type + liters).
4. **My orders** — track status: waiting → partner assigned → out for delivery → delivered.

## Delivery agent flow

1. **Go online** — enter agent name.
2. **Set location** — GPS, map search, or fallback (Mettur Main Road, Bhavani).
3. **New orders** — list of open customer orders within 25 km (with map).
4. **Accept order** — see customer name, bunk, fuel, delivery coordinates.
5. **Picked up from bunk** — after collecting fuel.
6. **Mark delivered** — when fuel is handed to the customer.

## Run

```bash
pip install -r requirements.txt
python app.py
```

- Customer: `http://127.0.0.1:5000/`
- Agent: `http://127.0.0.1:5000/agent/login`
- LAN: `http://<your-pc-ip>:5000`

## Tech stack

- Python / Flask
- SQLite (`petrol_network.db`)
- OpenStreetMap + Leaflet + Nominatim

## Project layout

```
app.py              # Customer routes
agent_routes.py     # Delivery agent routes (/agent/...)
agent_db.py         # Orders, agents, status updates
database.py         # Users, bunks, orders
osm_bunks.py        # Real petrol stations from OSM
templates/          # customer + agent/ HTML
static/js/          # maps, location, agent scripts
```
