import base64
import json
import logging
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.sessions.models import Session
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from blog_module.models import Post
from news_module.models import Article
from ticketing_module.notifications import ticket_notifications
from .models import NotificationRead, PushKey, PushSubscription, RoleAvailability
from .schedule import event_notification, scheduled_events

logger = logging.getLogger(__name__)


def b64url(value):
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def decode_key(value, length):
    if not isinstance(value, str) or len(value) > 160:
        raise ValueError("Invalid key")
    value = value.rstrip("=").replace("+", "-").replace("/", "_")
    raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    if len(raw) != length or b64url(raw) != value:
        raise ValueError("Invalid key")
    return raw


def valid_endpoint(endpoint):
    if not isinstance(endpoint, str) or len(endpoint) > 2048:
        return False
    try:
        url = urlsplit(endpoint)
        host = url.hostname or ""
        return (url.scheme == "https" and url.port in (None, 443) and url.path.startswith("/")
                and not url.username and not url.password and not url.fragment
                and (host in {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com"}
                     or host.endswith((".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com"))))
    except ValueError:
        return False


def push_keys():
    existing = PushKey.objects.filter(pk=1).first()
    if existing:
        return existing
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    key = ec.generate_private_key(ec.SECP256R1())
    private = b64url(key.private_numbers().private_value.to_bytes(32, "big"))
    public = b64url(key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))
    return PushKey.objects.get_or_create(pk=1, defaults={"private_key": private, "public_key": public})[0]


def notification_changes(subscription, now):
    user = subscription.user
    since = max(subscription.last_checked, now - timedelta(days=7))
    fresh_content = (
        NotificationRead.unread(Post.published.filter(published_at__gt=since, published_at__lte=now),
                                user, "blog:").exists()
        or NotificationRead.unread(Article.objects.published().visible_to(user).filter(
            published_at__gt=since, published_at__lte=now), user, "news:").exists()
    )
    seen = set(subscription.seen_events)
    events = [event_notification(event) for event in scheduled_events(user, now)
              if parse_datetime(event["starts_at"]) <= now + timedelta(hours=24)]
    keys = [event["key"] for event in events]
    seen.update(NotificationRead.objects.filter(user=user, key__in=keys).values_list("key", flat=True))
    tickets = ticket_notifications(user, since, now, limit=2)
    return fresh_content or any(key not in seen for key in keys), keys, tickets


def deliver(subscription, tickets=None):
    from pywebpush import webpush
    from requests import Session as HTTPSession

    if not valid_endpoint(subscription.endpoint):
        return False
    class PushHTTPSession(HTTPSession):
        def request(self, method, url, **kwargs):
            kwargs["allow_redirects"] = False
            return super().request(method, url, **kwargs)

    payload = {"title": "فانوس", "body": "اعلان تازه‌ای در سامانه داری. برای مشاهده وارد فانوس شو.", "url": "/dashboard/"}
    if tickets:
        payload.update(body="پیام تازه‌ای در بخش تیکت‌ها داری.", url=tickets[0]["url"] if len(tickets) == 1 else "/tickets/")
    with PushHTTPSession() as session:
        webpush(
            subscription_info={"endpoint": subscription.endpoint, "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth}},
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=push_keys().private_key,
            vapid_claims={"sub": settings.WEB_PUSH_SUBJECT},
            ttl=3600,
            timeout=10,
            requests_session=session,
        )
    return True


def dispatch_once(now=None):
    now = now or timezone.now()
    for subscription in PushSubscription.objects.select_related("user").iterator():
        user = subscription.user
        session = Session.objects.filter(session_key=subscription.session_key, expire_date__gt=now).first()
        if not session or str(session.get_decoded().get("_auth_user_id")) != str(user.pk):
            subscription.delete()
            continue
        if not user.is_active or (not user.is_superuser and not RoleAvailability.enabled(user.role)):
            continue
        try:
            changed, events, tickets = notification_changes(subscription, now)
            if tickets and not deliver(subscription, tickets):
                subscription.delete()
                continue
            if changed and not deliver(subscription):
                subscription.delete()
                continue
            PushSubscription.objects.filter(pk=subscription.pk, session_key=subscription.session_key).update(
                last_checked=now, seen_events=events
            )
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404, 410):
                subscription.delete()
            else:
                logger.warning("Push delivery failed for subscription %s (%s)", subscription.pk, type(exc).__name__)
