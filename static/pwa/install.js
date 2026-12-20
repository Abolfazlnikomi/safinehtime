(() => {
    const controls = document.querySelectorAll("[data-pwa-controls]");
    let promptEvent = null;
    const standalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
    const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    const secure = window.isSecureContext && "serviceWorker" in navigator;
    const register = () => navigator.serviceWorker.register("/sw.js", {scope: "/"})
        .then(() => navigator.serviceWorker.ready);
    let registration = secure ? register() : null;
    registration?.catch(() => { registration = null; });
    const csrf = () => decodeURIComponent((document.cookie.match(/(?:^|;\s*)csrftoken=([^;]*)/) || [])[1] || "");
    const pushSupported = secure && (!ios || standalone()) && "Notification" in window;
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
            headers: {"Content-Type": "application/json", "X-CSRFToken": csrf() || document.getElementById("notification-toggle")?.dataset.csrf || ""},
            body: JSON.stringify(payload)
        });
        if (!response.ok || response.redirected || !(await response.json()).ok) throw new Error("Subscription rejected");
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
        if (!pushSupported) {
            enable.disabled = true;
            status(element, ios && !standalone()
                ? "در Safari از منوی اشتراک‌گذاری «Add to Home Screen» را بزن، سپس فانوس را از صفحه اصلی باز کن."
                : !window.isSecureContext ? "برای اعلان، سایت را با HTTPS باز کن." : "این مرورگر از اعلان گوشی پشتیبانی نمی‌کند.");
            continue;
        }
        let manager, applicationServerKey, subscription;
        const busy = value => {
            enable.disabled = disable.disabled = value;
            if (inviteEnable) inviteEnable.disabled = value;
        };
        const showState = (active, message) => {
            enable.hidden = active;
            disable.hidden = !active;
            status(element, message);
        };
        const blocked = () => {
            showState(false, "اجازه اعلان مسدود شده؛ آن را در تنظیمات سایت و گوشی فعال کن و صفحه را دوباره باز کن.");
            if (invite) invite.hidden = true;
        };
        const sync = async () => {
            const payload = subscription.toJSON?.() || {};
            const encode = name => btoa(String.fromCharCode(...new Uint8Array(subscription.getKey(name))))
                .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
            await save({
                endpoint: subscription.endpoint,
                keys: {p256dh: payload.keys?.p256dh || encode("p256dh"), auth: payload.keys?.auth || encode("auth")}
            });
            showState(true, "اعلان گوشی فعال است.");
            if (invite) invite.hidden = true;
        };
        const prepare = async () => {
            busy(true);
            status(element, "در حال بررسی اعلان گوشی…");
            try {
                if (Notification.permission === "denied") return blocked();
                const worker = await (registration || register());
                manager = worker.pushManager;
                if (!manager) {
                    showState(false, "این مرورگر از اعلان گوشی پشتیبانی نمی‌کند.");
                    return;
                }
                const response = await fetch("/push/config/", {credentials: "same-origin", cache: "no-store"});
                if (!response.ok || response.redirected) throw new Error();
                const config = await response.json();
                const key = config.publicKey.replace(/-/g, "+").replace(/_/g, "/");
                const bytes = Uint8Array.from(atob(key + "=".repeat((4 - key.length % 4) % 4)), char => char.charCodeAt(0));
                subscription = await manager.getSubscription();
                const previous = subscription?.options?.applicationServerKey;
                if (previous && (previous.byteLength !== bytes.length || new Uint8Array(previous).some((value, index) => value !== bytes[index]))) {
                    await subscription.unsubscribe();
                    subscription = null;
                }
                applicationServerKey = bytes;
                if (subscription && Notification.permission === "granted") {
                    await sync();
                } else {
                    showState(false, "اعلان گوشی خاموش است.");
                    if (invite && !inviteDismissed() && Notification.permission === "default") invite.hidden = false;
                }
            } catch {
                showState(false, "بررسی اعلان کامل نشد؛ اتصال را بررسی کن و صفحه را دوباره باز کن.");
            } finally {
                busy(manager === null || Notification.permission === "denied");
            }
        };
        const enableNotifications = async () => {
            if (enable.disabled) return;
            if (!applicationServerKey) return prepare();
            busy(true);
            status(element, "در حال فعال‌سازی اعلان…");
            try {
                if (Notification.permission === "default" && Notification.requestPermission) {
                    const permission = await Notification.requestPermission();
                    if (permission === "denied") return blocked();
                    if (permission === "default") return showState(false, "درخواست بسته شد؛ برای دریافت اعلان، اجازه نمایش را تأیید کن.");
                }
                if (!subscription) {
                    subscription = await manager.subscribe({userVisibleOnly: true, applicationServerKey});
                }
                await sync();
                dismissInvite();
            } catch (error) {
                if (Notification.permission === "denied") blocked();
                else showState(false, error.name === "NotAllowedError"
                    ? "برای فعال‌سازی دوباره دکمه را بزن و اجازه نمایش اعلان را بده."
                    : "ثبت اعلان کامل نشد؛ اتصال اینترنت را بررسی کن و دوباره تلاش کن.");
            } finally {
                busy(Notification.permission === "denied");
            }
        };
        enable.addEventListener("click", enableNotifications);
        inviteEnable?.addEventListener("click", enableNotifications);
        disable.addEventListener("click", async () => {
            busy(true);
            try {
                await save({endpoint: subscription.endpoint, unsubscribe: true});
                await subscription.unsubscribe();
                subscription = null;
                showState(false, "اعلان گوشی غیرفعال شد.");
            } catch {
                status(element, "غیرفعال‌سازی انجام نشد؛ دوباره تلاش کن.");
            } finally {
                busy(false);
            }
        });
        prepare();
    }
    refreshInstall();
})();
