self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("push", (e) => {
  const d = e.data?.json().data;
  if (!d) return;
  e.waitUntil(self.registration.showNotification(d.title, {
    body: d.body, tag: d.incident_id, icon: "/icon-192.png", data: d,
  }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = `/#incidents/${e.notification.data.incident_id}`;
  e.waitUntil((async () => {
    const [open] = await self.clients.matchAll({ type: "window" });
    if (!open) return self.clients.openWindow(url);
    await open.focus();
    return open.navigate(url).catch(() => self.clients.openWindow(url));
  })());
});
