/**
 * Standard OpenStreetMap tiles only (no satellite).
 * Load after Leaflet.
 */
(function (global) {
  if (typeof L === "undefined") {
    return;
  }

  function addStreetMap(map) {
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution:
        "&copy; <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a>",
    }).addTo(map);
    return map;
  }

  /** Green petrol-bunk pin for map markers */
  function createBunkIcon() {
    return L.divIcon({
      className: "bunk-map-marker",
      html: '<span class="bunk-pin" title="Petrol bunk">⛽</span>',
      iconSize: [28, 28],
      iconAnchor: [14, 28],
      popupAnchor: [0, -28],
    });
  }

  global.MapLayers = {
    addStreetMap: addStreetMap,
    createBunkIcon: createBunkIcon,
  };
})(window);
