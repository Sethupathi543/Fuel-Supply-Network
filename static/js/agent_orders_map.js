(function () {
  const data = window.AGENT_ORDERS_MAP;
  const el = document.getElementById("orders-map");
  if (!data || !el) return;

  const map = L.map(el).setView([data.agent.lat, data.agent.lng], 12);
  MapLayers.addStreetMap(map);

  const markers = [];
  L.circleMarker([data.agent.lat, data.agent.lng], {
    radius: 9,
    color: "#fff",
    weight: 2,
    fillColor: "#3b82f6",
    fillOpacity: 1,
  })
    .addTo(map)
    .bindPopup("You (agent)");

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

  data.orders.forEach(function (o) {
    const cm = L.marker([o.clat, o.clng], { icon: destIcon, zIndexOffset: 1000 })
      .addTo(map)
      .bindPopup(
        '<strong style="color:#ef4444">DESTINATION</strong><br>Order #' +
          o.id +
          "<br>" +
          o.customer
      );
    markers.push(cm);
    if (o.blat != null && o.blng != null) {
      L.marker([o.blat, o.blng]).addTo(map).bindPopup("Bunk — order #" + o.id);
    }
  });

  markers.push(L.marker([data.agent.lat, data.agent.lng]));
  if (markers.length) {
    map.fitBounds(L.featureGroup(markers).getBounds().pad(0.12));
  }
})();
