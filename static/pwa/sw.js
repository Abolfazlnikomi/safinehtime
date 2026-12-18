self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));

self.addEventListener("fetch", event => {
    if (event.request.mode !== "navigate") return;
    event.respondWith(fetch(event.request).catch(() => new Response(
        '<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>فانوس</title><body style="font-family:Tahoma,sans-serif;text-align:center;padding:48px;color:#172554"><h1>اتصال اینترنت برقرار نیست</h1><p>برای استفاده از فانوس دوباره به اینترنت متصل شوید.</p><button onclick="location.reload()">تلاش دوباره</button></body></html>',
        {headers: {"Content-Type": "text/html; charset=utf-8"}, status: 503}
    )));
});

self.addEventListener("push", event => {
    let payload = {};
    try { payload = event.data ? event.data.json() : {}; } catch {}
    event.waitUntil(self.registration.showNotification(payload.title || "فانوس", {
        body: payload.body || "اعلان تازه‌ای در سامانه داری.",
        icon: "/static/pwa/icon-192.png",
        badge: "/static/pwa/icon-192.png",
        tag: "fanous-updates",
        dir: "rtl", lang: "fa",
        data: {url: "/dashboard/"}
    }));
});

self.addEventListener("notificationclick", event => {
    event.notification.close();
    event.waitUntil((async () => {
        const target = new URL("/dashboard/", self.location.origin).href;
        const windows = await self.clients.matchAll({type: "window", includeUncontrolled: true});
        for (const window of windows) {
            if (window.url === target) return window.focus();
        }
        return self.clients.openWindow(target);
    })());
});
