(function () {
  const banner = document.getElementById("notification-alerts");
  if (!banner) {
    return;
  }

  let lastIds = new Set();
  let pushEnabled = false;

  function showBanner(messages) {
    banner.innerHTML = "";
    messages.forEach(function (n) {
      const el = document.createElement("div");
      el.className = "alert alert-success notification-toast";
      el.textContent = n.message;
      banner.appendChild(el);
    });
  }

  function showBrowserNotification(title, body) {
    if (!pushEnabled || !("Notification" in window)) {
      return;
    }
    try {
      new Notification(title, { body: body, icon: "/static/favicon.ico" });
    } catch (e) {
      /* ignore */
    }
  }

  function requestPushPermission() {
    if (!("Notification" in window)) {
      return;
    }
    if (Notification.permission === "granted") {
      pushEnabled = true;
      return;
    }
    if (Notification.permission !== "denied") {
      Notification.requestPermission().then(function (p) {
        pushEnabled = p === "granted";
      });
    }
  }

  function poll() {
    fetch("/api/notifications", { cache: "no-store" })
      .then(function (res) {
        if (!res.ok) {
          return null;
        }
        return res.json();
      })
      .then(function (data) {
        if (!data || !data.notifications) {
          return;
        }
        const fresh = data.notifications.filter(function (n) {
          return !lastIds.has(n.id);
        });
        if (fresh.length) {
          showBanner(data.notifications.slice(0, 3));
          fresh.forEach(function (n) {
            lastIds.add(n.id);
            showBrowserNotification("Petrol Delivery", n.message);
          });
          fetch("/api/notifications/read", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({}),
          });
        }
      })
      .catch(function () {
        /* server offline */
      });
  }

  document.querySelectorAll(".alert-item").forEach(function (el) {
    lastIds.add(parseInt(el.getAttribute("data-id"), 10));
  });

  requestPushPermission();
  poll();
  setInterval(poll, 12000);
})();
