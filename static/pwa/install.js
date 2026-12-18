(() => {
    const controls = document.querySelectorAll("[data-pwa-controls]");
    let promptEvent = null;
    const standalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
    const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const secure = window.isSecureContext && "serviceWorker" in navigator;
    const registration = secure
        ? navigator.serviceWorker.register("/sw.js", {scope: "/"}).then(() => navigator.serviceWorker.ready)
        : Promise.reject(new Error("HTTPS required"));
    registration.catch(() => {});
    const csrf = () => decodeURIComponent((document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/) || [])[1] || "");
    const pushSupported = secure && "PushManager" in window && "Notification" in window;
    const invite = document.querySelector("[data-pwa-invite]");
    const inviteEnable = invite?.querySelector("[data-pwa-invite-enable]");
    const inviteStatus = invite?.querySelector("[data-pwa-invite-status]");
    const inviteKey = "fanous-push-invite-dismissed";
    const inviteDismissed = () => {
        try { return localStorage.getItem(inviteKey) === "1"; } catch { return false; }
    };
    const dismissInvite = () => {
        if (!invite) return;
        invite.hidden = true;
        try { localStorage.setItem(inviteKey, "1"); } catch {}
    };
    invite?.querySelector("[data-pwa-invite-dismiss]").addEventListener("click", dismissInvite);
    const status = (element, message) => {
        element.querySelector("[data-pwa-status]").textContent = message;
        if (invite && !invite.hidden) inviteStatus.textContent = message;
    };
    function refreshInstall() {
        controls.forEach(element => { element.querySelector("[data-pwa-install]").hidden = standalone(); });
    }
    window.addEventListener("beforeinstallprompt", event => {
        event.preventDefault();
        promptEvent = event;
        refreshInstall();
    });
    window.addEventListener("appinstalled", () => { promptEvent = null; refreshInstall(); });
    const save = async (payload) => {
        const response = await fetch("/push/subscription/", {
            method: "POST", credentials: "same-origin",
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrf()},
            body: JSON.stringify(payload)
        });
        if (!response.ok || response.redirected) throw new Error("Subscription rejected");
    };
    for (const element of controls) {
        const install = element.querySelector("[data-pwa-install]");
        const enable = element.querySelector("[data-pwa-enable]");
        const disable = element.querySelector("[data-pwa-disable]");
        install.addEventListener("click", async () => {
            if (promptEvent) {
                await promptEvent.prompt();
                promptEvent = null;
                refreshInstall();
            } else if (ios) {
                status(element, "در Safari گزینه اشتراک‌گذاری و سپس «Add to Home Screen» را انتخاب کن.");
            } else {
                status(element, "از منوی مرورگر گزینه نصب برنامه یا افزودن به صفحه اصلی را انتخاب کن.");
            }
        });
        if (!enable) continue;
        const refresh = async () => {
            if (!pushSupported) {
                status(element, ios && !standalone() ? "برای اعلان در آیفون، اول فانوس را به صفحه اصلی اضافه و از همان‌جا باز کن." : "اعلان دستگاه در این مرورگر در دسترس نیست.");
                enable.disabled = true;
                return;
            }
            try {
                const worker = await registration;
                const subscription = await worker.pushManager.getSubscription();
                enable.hidden = Boolean(subscription && Notification.permission === "granted");
                disable.hidden = !subscription;
                if (subscription && Notification.permission === "granted") {
                    const response = await fetch("/push/config/", {credentials: "same-origin", cache: "no-store"});
                    if (!response.ok || response.redirected) throw new Error();
                    await save(subscription.toJSON());
                    status(element, "اعلان گوشی فعال است.");
                } else if (Notification.permission === "denied") {
                    status(element, "اجازه اعلان مسدود شده؛ از تنظیمات مرورگر آن را فعال کن.");
                }
            } catch {
                enable.hidden = false;
                status(element, "ثبت اعلان کامل نشد؛ دوباره تلاش کن.");
            }
        };
        const enableNotifications = async () => {
            if (enable.disabled) return;
            enable.disabled = true;
            if (inviteEnable) inviteEnable.disabled = true;
            try {
                if (await Notification.requestPermission() !== "granted") {
                    status(element, "برای دریافت اعلان باید اجازه نمایش اعلان را بدهی.");
                    return;
                }
                const response = await fetch("/push/config/", {credentials: "same-origin", cache: "no-store"});
                if (!response.ok || response.redirected) throw new Error();
                const config = await response.json();
                const key = config.publicKey.replace(/-/g, "+").replace(/_/g, "/");
                const bytes = Uint8Array.from(atob(key + "=".repeat((4 - key.length % 4) % 4)), char => char.charCodeAt(0));
                const worker = await registration;
                const existing = await worker.pushManager.getSubscription();
                const subscription = existing || await worker.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: bytes});
                await save(subscription.toJSON());
                await refresh();
                dismissInvite();
            } catch {
                status(element, "فعال‌سازی اعلان ناموفق بود. اتصال اینترنت و اجازه مرورگر را بررسی کن.");
            } finally {
                enable.disabled = false;
                if (inviteEnable) inviteEnable.disabled = Notification.permission === "denied";
            }
        };
        enable.addEventListener("click", enableNotifications);
        if (pushSupported && invite && Notification.permission === "default" && !inviteDismissed()) {
            inviteEnable.addEventListener("click", enableNotifications);
            invite.hidden = false;
        }
        disable.addEventListener("click", async () => {
            try {
                const worker = await registration;
                const subscription = await worker.pushManager.getSubscription();
                if (subscription) {
                    await save({endpoint: subscription.endpoint, unsubscribe: true});
                    await subscription.unsubscribe();
                }
                status(element, "اعلان گوشی غیرفعال شد.");
                await refresh();
            } catch { status(element, "غیرفعال‌سازی انجام نشد؛ دوباره تلاش کن."); }
        });
        refresh();
    }
    refreshInstall();
})();
