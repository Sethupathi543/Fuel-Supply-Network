(function () {
  const data = window.ORDER_MAP;
  const el = document.getElementById("order-route-map");
  if (!data || !el) return;

  const map = L.map(el).setView([data.customer.lat, data.customer.lng], 13);
  MapLayers.addStreetMap(map);

  L.marker([data.bunk.lat, data.bunk.lng], { icon: MapLayers.createBunkIcon() })
    .addTo(map)
    .bindPopup("<strong>⛽ Petrol bunk</strong><br>" + data.bunk.label);

  const destIcon = L.divIcon({
    className: "track-marker track-destination",
    html:
      '<div class="dest-wrap">' +
      '<span class="dest-pin"></span>' +
      '<span class="dest-label">DESTINATION</span>' +
      "</div>",
    iconSize: [90, 48],
    iconAnchor: [45, 42],
  });
  L.marker([data.customer.lat, data.customer.lng], { icon: destIcon, zIndexOffset: 1000 })
    .addTo(map)
    .bindPopup(
      '<strong style="color:#ef4444">DESTINATION</strong><br>' + data.customer.label
    );

  map.fitBounds(
    L.latLngBounds(
      [data.bunk.lat, data.bunk.lng],
      [data.customer.lat, data.customer.lng]
    ).pad(0.2)
  );
})();
