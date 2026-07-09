(function () {
  const btn = document.getElementById("allow-location-btn");
  const statusEl = document.getElementById("location-status");
  const fallbackEl = document.getElementById("location-fallback");
  const manualForm = document.getElementById("manual-location-form");
  const fallbackBtn = document.getElementById("fallback-location-btn");
  let saving = false;

  const FALLBACK_LAT = window.FALLBACK_LAT;
  const FALLBACK_LNG = window.FALLBACK_LNG;
  const FALLBACK_NAME = window.FALLBACK_NAME || "Mettur Main Road, Bhavani";

  function afterSaveUrl() {
    if (window.RETURN_TO === "nearby") {
      return "/nearby";
    }
    return "/home";
  }

  function showFallback() {
    if (fallbackEl) {
      fallbackEl.open = true;
    }
  }

  function setStatus(message, isError) {
    statusEl.innerHTML = message;
    statusEl.classList.toggle("error", Boolean(isError));
  }

  function saveLocation(lat, lng) {
    if (saving) {
      return;
    }
    saving = true;
    btn.disabled = true;
    if (fallbackBtn) {
      fallbackBtn.disabled = true;
    }
    setStatus("Saving location…");
    fetch("/api/location", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ latitude: lat, longitude: lng }),
    })
      .then(function (res) {
        if (!res.ok) {
          throw new Error("save failed");
        }
        return res.json();
      })
      .then(function (data) {
        if (data && typeof data.bunks_found === "number") {
          setStatus(
            "Found " + data.bunks_found + " petrol bunk(s) near your location. Opening app…"
          );
          setTimeout(function () {
            window.location.replace(afterSaveUrl());
          }, 800);
          return;
        }
        window.location.replace(afterSaveUrl());
      })
      .catch(function () {
        setStatus("Could not save location. Try again.", true);
        saving = false;
        btn.disabled = false;
        if (fallbackBtn) {
          fallbackBtn.disabled = false;
        }
      });
  }

  function applyFallbackLocation(auto) {
    if (auto) {
      setStatus(
        "GPS unavailable. Using fallback: <strong>" +
          escapeHtml(FALLBACK_NAME) +
          "</strong>…"
      );
    }
    if (document.getElementById("manual-lat")) {
      document.getElementById("manual-lat").value = String(FALLBACK_LAT);
    }
    if (document.getElementById("manual-lng")) {
      document.getElementById("manual-lng").value = String(FALLBACK_LNG);
    }
    if (typeof window.setPickerCoords === "function") {
      window.setPickerCoords(FALLBACK_LAT, FALLBACK_LNG);
    }
    saveLocation(FALLBACK_LAT, FALLBACK_LNG);
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }

  function onGeoError(err) {
    btn.disabled = false;
    showFallback();
    if (err.code === 1) {
      setStatus(
        "Location was <strong>denied</strong>. Use the fallback button below or pick on the map.",
        true
      );
      return;
    }
    applyFallbackLocation(true);
  }

  function tryGetPosition(highAccuracy) {
    return new Promise(function (resolve, reject) {
      navigator.geolocation.getCurrentPosition(resolve, reject, {
        enableHighAccuracy: highAccuracy,
        timeout: highAccuracy ? 20000 : 30000,
        maximumAge: 300000,
      });
    });
  }

  btn.addEventListener("click", function () {
    if (!navigator.geolocation) {
      applyFallbackLocation(true);
      return;
    }
    setStatus("Waiting for permission…");
    btn.disabled = true;
    tryGetPosition(false)
      .catch(function () {
        return tryGetPosition(true);
      })
      .then(function (pos) {
        saveLocation(pos.coords.latitude, pos.coords.longitude);
      })
      .catch(onGeoError);
  });

  if (fallbackBtn) {
    fallbackBtn.addEventListener("click", function () {
      applyFallbackLocation(false);
    });
  }

  manualForm.addEventListener("submit", function (e) {
    e.preventDefault();
    const lat = parseFloat(document.getElementById("manual-lat").value.trim());
    const lng = parseFloat(document.getElementById("manual-lng").value.trim());
    if (
      Number.isNaN(lat) ||
      Number.isNaN(lng) ||
      lat < -90 ||
      lat > 90 ||
      lng < -180 ||
      lng > 180
    ) {
      setStatus("Enter valid latitude (-90 to 90) and longitude (-180 to 180).", true);
      return;
    }
    saveLocation(lat, lng);
  });
})();
