(function () {
  const btn = document.getElementById("allow-location-btn");
  const fallbackBtn = document.getElementById("fallback-location-btn");
  const statusEl = document.getElementById("location-status");
  const manualForm = document.getElementById("manual-location-form");
  const apiUrl = window.AGENT_LOCATION_API || "/agent/api/location";
  const afterSave = window.AGENT_AFTER_SAVE || "/agent/dashboard";
  let saving = false;

  function setStatus(msg, isError) {
    statusEl.textContent = msg;
    statusEl.classList.toggle("error", Boolean(isError));
  }

  function saveLocation(lat, lng) {
    if (saving) return;
    saving = true;
    setStatus("Saving…");
    fetch(apiUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ latitude: lat, longitude: lng }),
    })
      .then(function (res) {
        if (!res.ok) throw new Error("fail");
        return res.json();
      })
      .then(function () {
        window.location.replace(afterSave);
      })
      .catch(function () {
        setStatus("Could not save. Try again.", true);
        saving = false;
      });
  }

  if (btn) {
    btn.addEventListener("click", function () {
      if (!navigator.geolocation) {
        saveLocation(window.FALLBACK_LAT, window.FALLBACK_LNG);
        return;
      }
      setStatus("Getting GPS…");
      navigator.geolocation.getCurrentPosition(
        function (pos) {
          saveLocation(pos.coords.latitude, pos.coords.longitude);
        },
        function (err) {
          if (err.code === 1) {
            setStatus("GPS denied. Use map, search, or fallback button.", true);
            return;
          }
          saveLocation(window.FALLBACK_LAT, window.FALLBACK_LNG);
        },
        { enableHighAccuracy: false, timeout: 20000 }
      );
    });
  }

  if (fallbackBtn) {
    fallbackBtn.addEventListener("click", function () {
      if (typeof window.setPickerCoords === "function") {
        window.setPickerCoords(window.FALLBACK_LAT, window.FALLBACK_LNG);
      }
      saveLocation(window.FALLBACK_LAT, window.FALLBACK_LNG);
    });
  }

  if (manualForm) {
    manualForm.addEventListener("submit", function (e) {
      e.preventDefault();
      const lat = parseFloat(document.getElementById("manual-lat").value);
      const lng = parseFloat(document.getElementById("manual-lng").value);
      if (Number.isNaN(lat) || Number.isNaN(lng)) {
        setStatus("Invalid coordinates.", true);
        return;
      }
      saveLocation(lat, lng);
    });
  }
})();
