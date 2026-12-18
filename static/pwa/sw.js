const offlineFont = "/static/font/woff2/Vazirmatn.woff2";
const offlineFontCache = "fanous-offline-font";
const offlinePage = `<!doctype html>
<html lang="fa" dir="rtl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="theme-color" content="#10172b">
    <title>اتصال اینترنت قطع است | فانوس</title>
    <style>
        @font-face { font-family: Vazirmatn; src: url("${offlineFont}") format("woff2"); font-weight: 100 900; font-display: swap; }
        * { box-sizing: border-box; }
        body {
            margin: 0; min-height: 100vh; min-height: 100svh; padding: 1rem;
            display: grid; place-items: center; text-align: center;
            font-family: Vazirmatn, Tahoma, sans-serif; color: #fff9ee;
            background: radial-gradient(ellipse at 50% 30%, #2d3853, #10172b 68%);
        }
        main { width: min(100%, 28rem); }
        .lantern { display: block; width: min(100%, 21rem, 48svh); margin: auto; overflow: visible; }
        .lamp { transform-origin: 150px 24px; animation: sway 6.4s ease-in-out infinite alternate; }
        .flame, .core { transform-origin: 150px 194px; animation: flicker 1.37s ease-in-out infinite; }
        .core { animation-duration: .83s; animation-direction: reverse; }
        .glow { animation: pulse 2.13s ease-in-out infinite; }
        @keyframes sway { from { transform: rotate(-3deg); } to { transform: rotate(3deg); } }
        @keyframes flicker {
            0%, 100% { transform: skewX(-3deg); }
            17% { transform: skewX(5deg) scale(.94, 1.08); }
            34% { transform: skewX(2deg) scale(1.05, .94); }
            59% { transform: skewX(-7deg) scale(.92, 1.12); }
            73% { transform: skewX(-4deg) scale(1, .98); }
            86% { transform: skewX(1deg) scale(1.07, .91); }
        }
        @keyframes pulse { 0%, 100% { opacity: .91; } 23%, 68% { opacity: 1; } 46% { opacity: .76; } 84% { opacity: .84; } }
        @media (prefers-reduced-motion: reduce) { .lantern * { animation: none; } }
        .badge { display: inline-flex; align-items: center; gap: .45rem; padding: .3rem .8rem; border-radius: 2rem; background: #ffbc6717; color: #ffd899; font-size: .875rem; font-weight: 600; }
        h1 { margin: .85rem 0 .5rem; font-size: clamp(1.35rem, 5.4vw, 2rem); font-weight: 800; line-height: 1.6; }
        p { max-width: 21rem; margin: auto; color: #d0d9ee; line-height: 2; text-wrap: balance; }
        button { margin-top: 1.5rem; min-height: 48px; border: 0; border-radius: 1rem; padding: .65rem 2rem; background: linear-gradient(115deg, #ffe5ae, #ffbd68); color: #352312; font: inherit; font-weight: 750; cursor: pointer; }
        button:focus-visible { outline: 2px solid white; outline-offset: 4px; }
    </style>
</head>
<body>
    <main>
        <svg class="lantern" viewBox="0 0 300 288" fill="none" aria-hidden="true">
            <defs>
                <radialGradient id="light">
                    <stop stop-color="#fff6a0"/><stop offset=".22" stop-color="#ffab29" stop-opacity=".86"/>
                    <stop offset=".53" stop-color="#ff781e" stop-opacity=".31"/><stop offset="1" stop-color="#ff7512" stop-opacity="0"/>
                </radialGradient>
                <linearGradient id="brass">
                    <stop stop-color="#492824"/><stop offset=".1" stop-color="#b46734"/><stop offset=".26" stop-color="#ffe3a2"/>
                    <stop offset=".4" stop-color="#cb8443"/><stop offset=".72" stop-color="#663225"/>
                    <stop offset=".91" stop-color="#e59d54"/><stop offset="1" stop-color="#693724"/>
                </linearGradient>
                <linearGradient id="glass">
                    <stop stop-color="#ffb55c" stop-opacity=".55"/><stop offset=".18" stop-color="#ffecd4" stop-opacity=".12"/>
                    <stop offset=".7" stop-color="#ff9e24" stop-opacity=".06"/><stop offset="1" stop-color="#ffdf94" stop-opacity=".48"/>
                </linearGradient>
                <linearGradient id="fire" x2="0" y2="1">
                    <stop stop-color="#ff6a12"/><stop offset=".6" stop-color="#ffdc39"/><stop offset="1" stop-color="#fffdeb"/>
                </linearGradient>
            </defs>
            <g class="lamp">
                <circle class="glow" cx="150" cy="166" r="148" fill="url(#light)"/>
                <path d="M86 111C74 8 226 8 214 111" stroke="url(#brass)" stroke-width="5"/>
                <circle cx="150" cy="66" r="11" stroke="url(#brass)" stroke-width="5"/>
                <path d="M109 112C111 146 80 186 116 222H184C220 186 189 146 191 112Z" fill="url(#glass)" stroke="#ffda9a" stroke-opacity=".78" stroke-width="2"/>
                <path d="M118 126C117 148 103 170 111 192M184 144Q195 177 187 192" stroke="#fff7dc" stroke-opacity=".7" stroke-width="4" stroke-linecap="round"/>
                <circle class="glow" cx="150" cy="173" r="74" fill="url(#light)"/>
                <path class="flame" d="M150 195C123 190 137 166 146 153Q152 143 147 128C171 149 151 154 166 167Q168 163 168 158C181 186 161 195 150 195Z" fill="url(#fire)"/>
                <path class="core" d="M150 195C133 189 149 173 151 158C152 174 171 188 150 195Z" fill="#fffde1"/>
                <path d="M150 200V190" stroke="#603121" stroke-width="4"/>
                <g fill="url(#brass)" stroke="#542e22" stroke-width="1.5">
                    <path d="M115 222L125 206H175L185 222Z"/>
                    <rect x="132" y="197" width="36" height="10" rx="4"/>
                    <path d="M97 225Q69 210 76 165L82 108H95L88 169Q84 201 112 220ZM203 225Q231 210 224 165L218 108H205L212 169Q216 201 188 220Z"/>
                    <path d="M83 108Q113 101 122 79Q150 69 178 79Q187 101 217 108Z"/>
                    <rect x="78" y="105" width="144" height="12" rx="6"/>
                    <path d="M99 219H201Q202 235 214 245H86Q98 235 99 219Z"/>
                    <rect x="91" y="215" width="118" height="10" rx="5"/>
                    <rect x="81" y="242" width="138" height="12" rx="6"/>
                </g>
                <path d="M126 90H174" stroke="#49281c" stroke-width="8" stroke-dasharray="4 7" />
                <path d="M91 117H209M107 215H193M90 243H210" stroke="#ffdc88" stroke-width="2"/>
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
