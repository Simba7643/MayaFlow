/* Push notifications only. Business data and API responses are never cached. */
self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch {
    payload = { body: event.data?.text() || "You have a new update." };
  }
  event.waitUntil(
    self.registration.showNotification(payload.title || "MayaFlow", {
      body: payload.body || "Your workspace has an update.",
      icon: "/brand/mayaflow-symbol.png",
      tag: payload.id || "mayaflow-update",
      data: {
        url:
          typeof payload.url === "string" &&
          payload.url.startsWith("/") &&
          !payload.url.startsWith("//")
            ? payload.url
            : "/workspace/notifications",
      },
    }),
  );
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(
    event.notification.data?.url || "/workspace/notifications",
    self.location.origin,
  ).href;
  event.waitUntil(
    clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then(async (windows) => {
        for (const client of windows)
          if (new URL(client.url).origin === self.location.origin) {
            await client.navigate(target);
            return client.focus();
          }
        return clients.openWindow(target);
      }),
  );
});
