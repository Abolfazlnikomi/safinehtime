import json

from django.contrib.auth.decorators import login_required
from django.http import FileResponse, JsonResponse
from django.templatetags.static import static
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from django.contrib.staticfiles import finders

from .models import PushSubscription
from .push import b64url, decode_key, push_keys, valid_endpoint


@require_GET
def manifest(request):
    return JsonResponse({
        "id": "/", "name": "سامانه آموزشی فانوس", "short_name": "فانوس",
        "description": "سامانه مشاوره و پشتیبانی تحصیلی", "lang": "fa", "dir": "rtl",
        "start_url": "/dashboard/", "scope": "/", "display": "standalone",
        "background_color": "#f8fafc", "theme_color": "#172554",
        "icons": [
            {"src": static(f"pwa/icon-{size}.png"), "sizes": f"{size}x{size}", "type": "image/png", "purpose": "any"}
            for size in (192, 512)
        ] + [{"src": static("pwa/maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }, content_type="application/manifest+json", json_dumps_params={"ensure_ascii": False})


@require_GET
def service_worker(request):
    response = FileResponse(open(finders.find("pwa/sw.js"), "rb"), content_type="application/javascript")
    response["Cache-Control"] = "no-cache"
    response["Service-Worker-Allowed"] = "/"
    return response


@login_required
@never_cache
@ensure_csrf_cookie
@require_GET
def push_config(request):
    return JsonResponse({"publicKey": push_keys().public_key, "userId": request.user.pk})


@login_required
@never_cache
@require_POST
def push_subscription(request):
    try:
        payload = json.loads(request.body)
        endpoint = payload["endpoint"]
        if not valid_endpoint(endpoint):
            raise ValueError
        if payload.get("unsubscribe") is True:
            PushSubscription.objects.filter(user=request.user, endpoint=endpoint).delete()
            return JsonResponse({"ok": True})
        keys = payload["keys"]
        public = decode_key(keys["p256dh"], 65)
        if public[0] != 4:
            raise ValueError
        auth = decode_key(keys["auth"], 16)
    except (ValueError, TypeError, KeyError, UnicodeError):
        return JsonResponse({"ok": False}, status=400)
    if not request.session.session_key:
        request.session.save()
    existing = PushSubscription.objects.filter(endpoint=endpoint, user=request.user).first()
    defaults = {"user": request.user, "session_key": request.session.session_key,
                "p256dh": b64url(public), "auth": b64url(auth)}
    if not existing:
        defaults.update(last_checked=timezone.now(), seen_events=[])
    PushSubscription.objects.update_or_create(endpoint=endpoint, defaults=defaults)
    return JsonResponse({"ok": True})
