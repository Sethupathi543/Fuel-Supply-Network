(function () {
  const mapEl = document.getElementById("location-map");
  if (!mapEl) {
    return;
  }

  const latInput = document.getElementById("manual-lat");
  const lngInput = document.getElementById("manual-lng");
  const searchInput = document.getElementById("address-search");
  const searchBtn = document.getElementById("address-search-btn");

  let map = null;
  let marker = null;
  let bunkMarkers = [];
  let bunkLoadTimer = null;

  function readCoords() {
    const lat = parseFloat(latInput.value);
    const lng = parseFloat(lngInput.value);
    if (Number.isNaN(lat) || Number.isNaN(lng)) {
      return null;
    }
    return { lat: lat, lng: lng };
  }

  function setCoords(lat, lng) {
    latInput.value = lat.toFixed(6);
    lngInput.value = lng.toFixed(6);
    loadPetrolBunksOnMap(lat, lng);
  }

  function clearBunkMarkers() {
    bunkMarkers.forEach(function (m) {
      map.removeLayer(m);
    });
    bunkMarkers = [];
  }

  function loadPetrolBunksOnMap(lat, lng) {
    if (!map) {
      return;
    }
    clearTimeout(bunkLoadTimer);
    bunkLoadTimer = setTimeout(function () {
      fetch(
        "/api/bunks/preview?lat=" +
          encodeURIComponent(lat) +
          "&lng=" +
          encodeURIComponent(lng),
        { cache: "no-store" }
      )
        .then(function (res) {
          return res.ok ? res.json() : { bunks: [] };
        })
        .then(function (data) {
          clearBunkMarkers();
          const bunkIcon = MapLayers.createBunkIcon();
          (data.bunks || []).forEach(function (bunk) {
            const m = L.marker([bunk.latitude, bunk.longitude], { icon: bunkIcon })
              .addTo(map)
              .bindPopup("<strong>⛽ " + bunk.name + "</strong><br>Petrol bunk");
            bunkMarkers.push(m);
          });
        })
        .catch(function () {
          /* ignore */
        });
    }, 400);
  }

  function placeMarker(lat, lng) {
    if (!marker) {
      marker = L.marker([lat, lng], { draggable: true }).addTo(map);
      marker.on("dragend", function () {
        const pos = marker.getLatLng();
        setCoords(pos.lat, pos.lng);
      });
    } else {
      marker.setLatLng([lat, lng]);
    }
    map.setView([lat, lng], Math.max(map.getZoom(), 14));
    loadPetrolBunksOnMap(lat, lng);
  }

  window.setPickerCoords = function (lat, lng) {
    placeMarker(lat, lng);
    latInput.value = lat.toFixed(6);
    lngInput.value = lng.toFixed(6);
    loadPetrolBunksOnMap(lat, lng);
  };

  function initMap() {
    const initial = readCoords() || {
      lat: window.FALLBACK_LAT || window.DEMO_LAT || 11.4527483,
      lng: window.FALLBACK_LNG || window.DEMO_LNG || 77.688559,
    };

    map = L.map(mapEl).setView([initial.lat, initial.lng], 14);
    MapLayers.addStreetMap(map);

    placeMarker(initial.lat, initial.lng);
    if (!readCoords()) {
      latInput.value = initial.lat.toFixed(6);
      lngInput.value = initial.lng.toFixed(6);
    }

    map.on("click", function (e) {
      placeMarker(e.latlng.lat, e.latlng.lng);
      setCoords(e.latlng.lat, e.latlng.lng);
    });

    latInput.addEventListener("change", syncFromInputs);
    lngInput.addEventListener("change", syncFromInputs);
  }

  function syncFromInputs() {
    const coords = readCoords();
    if (coords) {
      placeMarker(coords.lat, coords.lng);
    }
  }

  function searchAddress() {
    const query = (searchInput.value || "").trim();
    if (!query) {
      return;
    }
    const statusEl = document.getElementById("location-status");
    if (statusEl) {
      statusEl.textContent = "Searching address…";
    }

    fetch(
      "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" +
        encodeURIComponent(query),
      { headers: { Accept: "application/json" } }
    )
      .then(function (res) {
        return res.json();
      })
      .then(function (results) {
        if (!results.length) {
          if (statusEl) {
            statusEl.textContent = "Address not found. Try another search or click the map.";
            statusEl.classList.add("error");
          }
          return;
        }
        const lat = parseFloat(results[0].lat);
        const lng = parseFloat(results[0].lon);
        placeMarker(lat, lng);
        setCoords(lat, lng);
        if (statusEl) {
          statusEl.textContent =
            "Location set. Petrol bunks on map are saved from OpenStreetMap.";
          statusEl.classList.remove("error");
        }
      })
      .catch(function () {
        if (statusEl) {
          statusEl.textContent = "Search failed. Check internet or click the map.";
          statusEl.classList.add("error");
        }
      });
  }

  if (searchBtn) {
    searchBtn.addEventListener("click", searchAddress);
  }
  if (searchInput) {
    searchInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter") {
        e.preventDefault();
        searchAddress();
      }
    });
  }

  initMap();
})();
