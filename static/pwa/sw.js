const offlineFont = "/static/font/woff2/AriaWeb-Regular.woff2";
const offlineFontCache = "fanous-offline-font";
const offlinePage = `<!doctype html>
<html lang="fa" dir="rtl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="theme-color" content="#151d38">
    <title>اتصال اینترنت قطع است | فانوس</title>
    <style>
        @font-face { font-family: Aria; src: url("${offlineFont}") format("woff2"); font-display: swap; }
        * { box-sizing: border-box; }
        body { margin: 0; min-height: 100vh; min-height: 100svh; display: grid; place-items: center; padding: 1.25rem; font-family: Aria, Tahoma, sans-serif; color: #f8faff; background: radial-gradient(ellipse at 25% 18%, #493265, transparent 62%), radial-gradient(ellipse at 88% 84%, #195063, transparent 58%), #151d38; }
        main { width: min(100%, 29rem); padding: clamp(1.5rem, 6vw, 2.75rem); border: 1px solid #ffffff29; border-radius: 2rem; background: #1a223ae8; box-shadow: 0 24px 75px #070c2566; text-align: center; }
        .lantern { display: block; width: 10rem; max-width: 100%; height: auto; margin: 0 auto .75rem; }
        .flame { transform-origin: 80px 110px; animation: flicker 5s ease-in-out infinite; }
        .glow { animation: flicker 5s ease-in-out infinite; transform-origin: center; }
        @keyframes flicker { 0%, 100% { opacity: .88; transform: scale(1); } 28%, 70% { opacity: 1; transform: scale(1.07); } 47% { opacity: .3; transform: scale(.8); } 54% { opacity: .08; transform: scale(.64); } }
        .badge { display: inline-flex; align-items: center; gap: .5rem; padding: .35rem .78rem; border-radius: 999px; background: #ffc18419; color: #ffd4ac; font-size: .8rem; }
        h1 { margin: 1rem 0 .6rem; font-size: clamp(1.35rem, 5vw, 1.85rem); }
        p { margin: 0; color: #c8d4eb; line-height: 1.9; }
        button { margin-top: 1.6rem; min-height: 46px; border: 0; border-radius: .9rem; padding: .6rem 1.3rem; background: linear-gradient(110deg, #a6e8e5, #c7caff); color: #19213d; font: inherit; font-weight: bold; cursor: pointer; }
        button:focus-visible { outline: 2px solid #fff; outline-offset: 4px; }
        @media (prefers-reduced-motion: reduce) { .flame, .glow { animation: none; } }
    </style>
</head>
<body>
    <main>
        <svg class="lantern" viewBox="0 0 160 150" fill="none" aria-hidden="true">
            <defs>
                <radialGradient id="ember"><stop stop-color="#ffad66" stop-opacity=".7"/><stop offset="1" stop-color="#ff7967" stop-opacity="0"/></radialGradient>
                <linearGradient id="fire" x1="60" y1="108" x2="96" y2="53" gradientUnits="userSpaceOnUse"><stop stop-color="#ff775e"/><stop offset="1" stop-color="#ffe69c"/></linearGradient>
                <linearGradient id="frame" x1="44" y1="27" x2="116" y2="128" gradientUnits="userSpaceOnUse"><stop stop-color="#939def"/><stop offset="1" stop-color="#6fc4ce"/></linearGradient>
            </defs>
            <circle class="glow" cx="80" cy="78" r="72" fill="url(#ember)"/>
            <rect x="47" y="41" width="66" height="80" rx="20" fill="#202b47" fill-opacity=".6" stroke="url(#frame)" stroke-width="3"/>
            <path d="M70 40v-8a10 10 0 0 1 20 0v8M45 43h70M44 122h72" stroke="url(#frame)" stroke-width="4" stroke-linecap="round"/>
            <g class="flame">
                <path d="M80 110c-12 0-20-8-20-19 0-10 7-15 9-24 4 3 6 7 7 10 7-9 9-15 7-24 12 10 18 22 18 36 0 13-9 21-21 21Z" fill="url(#fire)"/>
                <path d="M81 106c-6 0-10-4-10-10 0-5 5-9 9-16 1 5 11 8 11 16 0 6-4 10-10 10Z" fill="#fff2bd"/>
            </g>
        </svg>
        <span class="badge">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
                <path d="M3 8a14 14 0 0 1 3.2-2M10 4.8A14 14 0 0 1 21 8M6 12a9 9 0 0 1 4-2M14 10a9 9 0 0 1 4 2M9 16a4.5 4.5 0 0 1 5-.8M3 3l18 18"/>
                <circle cx="12" cy="20" r="1" fill="currentColor" stroke="none"/>
            </svg>
            آفلاین
        </span>
        <h1>اتصال اینترنت برقرار نیست</h1>
        <p>اتصال اینترنتت رو بررسی کن و دوباره تلاش کن تا به فانوس برگردی.</p>
        <button type="button" onclick="location.reload()">تلاش دوباره</button>
    </main>
</body>
</html>`;

self.addEventListener("install", event => {
    event.waitUntil(Promise.all([
        self.skipWaiting(),
        caches.open(offlineFontCache).then(cache => cache.add(offlineFont)).catch(() => {})
    ]));
});
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));

self.addEventListener("fetch", event => {
    if (event.request.method === "GET" && event.request.url === new URL(offlineFont, self.location.origin).href) {
        event.respondWith(caches.match(event.request).then(cached => cached || fetch(event.request), () => fetch(event.request)));
        return;
    }
    if (event.request.mode !== "navigate") return;
    event.respondWith(fetch(event.request).catch(() => new Response(
        offlinePage,
        {headers: {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}, status: 503}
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
