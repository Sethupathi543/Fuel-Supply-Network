(function () {
  const statusEl = document.getElementById("status");
  const listEl = document.getElementById("bunk-list");
  const refreshBtn = document.getElementById("refresh-btn");
  let map = null;
  let markers = [];

  function setStatus(message, isError) {
    statusEl.textContent = message;
    statusEl.classList.toggle("error", Boolean(isError));
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function clearMarkers() {
    markers.forEach(function (m) {
      m.remove();
    });
    markers = [];
  }

  function initMap(lat, lng) {
    if (!map) {
      map = L.map("map").setView([lat, lng], 13);
      MapLayers.addStreetMap(map);
    } else {
      map.setView([lat, lng], 13);
    }
    clearMarkers();
    const userMarker = L.circleMarker([lat, lng], {
      radius: 10,
      color: "#ffffff",
      weight: 2,
      fillColor: "#3b82f6",
      fillOpacity: 1,
    })
      .addTo(map)
      .bindPopup("You");
    markers.push(userMarker);
    return userMarker;
  }

  function addBunkMarkers(bunks) {
    const bunkIcon = MapLayers.createBunkIcon();
    bunks.forEach(function (bunk) {
      const marker = L.marker([bunk.latitude, bunk.longitude], { icon: bunkIcon })
        .addTo(map)
        .bindPopup(
          "<strong>⛽ " +
            escapeHtml(bunk.name) +
            "</strong><br>Petrol bunk · " +
            bunk.distance_km +
            " km away"
        );
      markers.push(marker);
    });
    if (bunks.length && markers.length) {
      const group = L.featureGroup(markers);
      map.fitBounds(group.getBounds().pad(0.15));
    }
  }

  function renderList(bunks) {
    listEl.innerHTML = "";
    if (!bunks.length) {
      setStatus("No nearby bunks found within 15 km. Try changing your location.");
      listEl.classList.add("hidden");
      return;
    }
    const osmCount = bunks.filter(function (b) {
      return b.source === "osm";
    }).length;
    let msg =
      "Found " + bunks.length + " petrol bunk(s) on the map near you (saved from map data).";
    if (osmCount) {
      msg += " " + osmCount + " from OpenStreetMap (same sources as Google Maps fuel places).";
    }
    setStatus(msg);
    listEl.classList.remove("hidden");

    bunks.forEach(function (bunk) {
      const li = document.createElement("li");
      li.innerHTML =
        '<div class="bunk-info">' +
        "<strong>" +
        escapeHtml(bunk.name) +
        "</strong>" +
        "<span>" +
        bunk.distance_km +
        " km away</span>" +
        "</div>" +
        '<a href="/order/' +
        bunk.id +
        '" class="btn btn-primary">Order</a>';
      listEl.appendChild(li);
    });
  }

  function renderAll(data) {
    const lat = data.user.latitude;
    const lng = data.user.longitude;
    initMap(lat, lng);
    addBunkMarkers(data.bunks);
    renderList(data.bunks);
    setTimeout(function () {
      if (map) {
        map.invalidateSize();
      }
    }, 150);
  }

  function loadNearby() {
    setStatus("Loading nearby bunks…");
    fetch("/api/nearby", { cache: "no-store" })
      .then(function (res) {
        if (res.status === 403) {
          window.location.replace("/location");
          return null;
        }
        if (!res.ok) {
          throw new Error("Failed to load bunks");
        }
        return res.json();
      })
      .then(function (data) {
        if (!data) {
          return;
        }
        renderAll(data);
      })
      .catch(function () {
        setStatus("Could not load bunks. Check the server is running.", true);
      });
  }

  function saveAndReload(lat, lng) {
    setStatus("Updating location…");
    refreshBtn.disabled = true;
    fetch("/api/location", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ latitude: lat, longitude: lng }),
    })
      .then(function (res) {
        if (!res.ok) {
          throw new Error("save failed");
        }
        loadNearby();
      })
      .catch(function () {
        setStatus("Could not update location.", true);
      })
      .finally(function () {
        refreshBtn.disabled = false;
      });
  }

  function applyGpsFallback() {
    fetch("/api/fallback-location", { cache: "no-store" })
      .then(function (res) {
        return res.json();
      })
      .then(function (fb) {
        setStatus("GPS failed. Using " + fb.name + "…");
        saveAndReload(fb.latitude, fb.longitude);
      })
      .catch(function () {
        setStatus("GPS failed. Use Change location to set your position.", true);
      });
  }

  function requestLocationRefresh() {
    if (!navigator.geolocation) {
      applyGpsFallback();
      return;
    }
    setStatus("Getting GPS…");
    navigator.geolocation.getCurrentPosition(
      function (pos) {
        saveAndReload(pos.coords.latitude, pos.coords.longitude);
      },
      function (err) {
        if (err.code === 1) {
          setStatus("Location denied. Use Change location or fallback on the location page.", true);
          return;
        }
        applyGpsFallback();
      },
      { enableHighAccuracy: false, timeout: 20000, maximumAge: 0 }
    );
  }

  refreshBtn.addEventListener("click", requestLocationRefresh);
  loadNearby();

  window.addEventListener("pageshow", function (event) {
    if (event.persisted) {
      loadNearby();
    }
  });
})();
