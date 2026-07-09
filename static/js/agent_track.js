(function () {
  const data = window.TRACK_DATA;
  const mapEl = document.getElementById("track-map");
  const statusEl = document.getElementById("track-status");
  const hintEl = document.getElementById("track-hint");
  const refreshGpsBtn = document.getElementById("refresh-gps-btn");
  const reloadRouteBtn = document.getElementById("reload-route-btn");

  if (!data || !mapEl) {
    return;
  }

  let map = null;
  let routeLayer = null;
  let markers = [];
  let agentPos = { lat: data.agent.lat, lng: data.agent.lng };

  function setStatus(msg, isError) {
    statusEl.textContent = msg;
    statusEl.classList.toggle("error", Boolean(isError));
  }

  function setHint(msg) {
    if (hintEl) {
      hintEl.textContent = msg;
    }
  }

  function clearMapLayers() {
    if (routeLayer) {
      map.removeLayer(routeLayer);
      routeLayer = null;
    }
    markers.forEach(function (m) {
      map.removeLayer(m);
    });
    markers = [];
  }

  function addMarker(lat, lng, label, className) {
    const icon = L.divIcon({
      className: "track-marker " + (className || ""),
      html: "<span></span>",
      iconSize: [16, 16],
      iconAnchor: [8, 8],
    });
    const m = L.marker([lat, lng], { icon: icon }).addTo(map).bindPopup(label);
    markers.push(m);
    return m;
  }

  function addDestinationMarker(lat, lng, label) {
    const icon = L.divIcon({
      className: "track-marker track-destination",
      html:
        '<div class="dest-wrap">' +
        '<span class="dest-pin"></span>' +
        '<span class="dest-label">DESTINATION</span>' +
        "</div>",
      iconSize: [90, 48],
      iconAnchor: [45, 42],
    });
    const popup =
      '<strong style="color:#ef4444">DESTINATION</strong><br>' + label;
    const m = L.marker([lat, lng], { icon: icon, zIndexOffset: 1000 })
      .addTo(map)
      .bindPopup(popup);
    markers.push(m);
    return m;
  }

  function fetchOsrmRoute(waypoints) {
    const coordStr = waypoints
      .map(function (w) {
        return w.lng + "," + w.lat;
      })
      .join(";");
    const url =
      "https://router.project-osrm.org/route/v1/driving/" +
      coordStr +
      "?overview=full&geometries=geojson";

    return fetch(url)
      .then(function (res) {
        return res.json();
      })
      .then(function (json) {
        if (json.code !== "Ok" || !json.routes || !json.routes.length) {
          throw new Error("no route");
        }
        return json.routes[0];
      });
  }

  function drawRouteFromGeojson(coordinates) {
    const latlngs = coordinates.map(function (c) {
      return [c[1], c[0]];
    });
    routeLayer = L.polyline(latlngs, {
      color: "#16a34a",
      weight: 6,
      opacity: 0.85,
    }).addTo(map);
    map.fitBounds(routeLayer.getBounds(), { padding: [40, 40] });
  }

  function straightFallback(waypoints) {
    const latlngs = waypoints.map(function (w) {
      return [w.lat, w.lng];
    });
    routeLayer = L.polyline(latlngs, {
      color: "#16a34a",
      weight: 4,
      opacity: 0.7,
      dashArray: "8, 8",
    }).addTo(map);
    map.fitBounds(routeLayer.getBounds(), { padding: [40, 40] });
    setStatus("Straight-line route (road routing unavailable).", true);
  }

  function buildWaypoints() {
    const points = [{ lat: agentPos.lat, lng: agentPos.lng }];
    if (data.status === "accepted" && data.bunk) {
      points.push({ lat: data.bunk.lat, lng: data.bunk.lng });
      points.push({ lat: data.customer.lat, lng: data.customer.lng });
      setHint("Full route: you → petrol bunk (pickup) → customer delivery.");
      return points;
    }
    points.push({ lat: data.customer.lat, lng: data.customer.lng });
    if (data.status === "picked_up") {
      setHint("Drive to the customer — follow the green road route.");
    }
    return points;
  }

  function renderMarkers(waypoints) {
    addMarker(agentPos.lat, agentPos.lng, "<strong>You</strong> (agent)", "dot-agent");
    if (data.status === "accepted" && data.bunk) {
      addMarker(
        data.bunk.lat,
        data.bunk.lng,
        "<strong>Petrol bunk</strong><br>" + data.bunk.label,
        "dot-bunk"
      );
    }
    addDestinationMarker(
      data.customer.lat,
      data.customer.lng,
      data.customer.label
    );
  }

  function loadRoute() {
    setStatus("Calculating driving route…");
    clearMapLayers();
    renderMarkers();

    const waypoints = buildWaypoints();

    fetchOsrmRoute(waypoints)
      .then(function (route) {
        const km = (route.distance / 1000).toFixed(1);
        const mins = Math.round(route.duration / 60);
        drawRouteFromGeojson(route.geometry.coordinates);
        setStatus("Route ready: " + km + " km, about " + mins + " min driving.");
      })
      .catch(function () {
        straightFallback(waypoints);
      });
  }

  function initMap() {
    map = L.map(mapEl).setView([agentPos.lat, agentPos.lng], 13);
    MapLayers.addStreetMap(map);
    loadRoute();
    setTimeout(function () {
      map.invalidateSize();
    }, 200);
  }

  function updateAgentGps() {
    if (!navigator.geolocation) {
      setStatus("GPS not available on this device.", true);
      return;
    }
    setStatus("Updating your position…");
    navigator.geolocation.getCurrentPosition(
      function (pos) {
        agentPos.lat = pos.coords.latitude;
        agentPos.lng = pos.coords.longitude;
        fetch(data.locationApi, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            latitude: agentPos.lat,
            longitude: agentPos.lng,
          }),
        }).finally(function () {
          loadRoute();
        });
      },
      function () {
        setStatus("Could not get GPS. Using last saved position.", true);
        loadRoute();
      },
      { enableHighAccuracy: true, timeout: 15000 }
    );
  }

  refreshGpsBtn.addEventListener("click", updateAgentGps);
  reloadRouteBtn.addEventListener("click", loadRoute);

  initMap();
})();
