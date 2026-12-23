from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from auth_module.models import UserRole
from blog_module.models import Post
from news_module.models import Article
from ticketing_module.notifications import ticket_notifications
from .models import NotificationRead
from .schedule import event_notification, scheduled_events


ROLE_COPY = {
    UserRole.STUDENT: ("دانش‌آموز پرتلاش فانوس", "امروز هم یک فرصت تازه برای نزدیک‌تر شدن به هدفت داری."),
    UserRole.CONSULTANT: ("مشاور همراه فانوس", "حضور تو می‌تواند مسیر یک دانش‌آموز را روشن‌تر کند."),
    UserRole.PROVINCE_TRUSTEE: ("راهبر استانی فانوس", "نبض مسیر آموزشی استان امروز در دستان توست."),
    UserRole.CONTENT_MODERATOR: ("ناظر محتوای فانوس", "کیفیت هر محتوا، روشنایی مسیر یادگیری را بیشتر می‌کند."),
    UserRole.ADMIN: ("مدیر فانوس", "امروز هم مرکز کنترل سامانه آماده تصمیم‌های دقیق توست."),
}


def _day_greeting():
    hour = timezone.localtime().hour
    if hour < 12:
        return "صبح روشن بخیر"
    if hour < 17:
        return "ظهر دل‌انگیز بخیر"
    if hour < 21:
        return "عصر پرانرژی بخیر"
    return "شب آرام بخیر"


def fanous_shell(request):
    if not request.user.is_authenticated or getattr(getattr(request, 'resolver_match', None), 'app_name', '') == 'landing_module':
        return {}

    now = timezone.now()
    legacy = NotificationRead.objects.filter(user=request.user, key__startswith="legacy:").values_list(
        "key", flat=True).first()
    last_seen = request.user.date_joined - timedelta(microseconds=1)
    if legacy:
        last_seen = max(last_seen, parse_datetime(legacy.removeprefix("legacy:")))

    posts = list(
        NotificationRead.unread(Post.published.filter(published_at__gt=last_seen), request.user, "blog:")
        .only("title", "slug", "published_at")[:6]
    )
    articles = list(
        NotificationRead.unread(Article.objects.published(), request.user, "news:")
        .visible_to(request.user)
        .filter(published_at__gt=last_seen)
        .only("title", "slug", "published_at")[:6]
    )
    items = [
        {
            "kind": "blog", "key": f"blog:{item.pk}",
            "title": item.title,
            "published_at": item.published_at,
            "url": reverse("blog:post_detail", kwargs={"slug": item.slug}),
        }
        for item in posts
    ] + [
        {
            "kind": "news", "key": f"news:{item.pk}",
            "title": item.title,
            "published_at": item.published_at,
            "url": reverse("news_module:article_detail", kwargs={"slug": item.slug}),
        }
        for item in articles
    ]
    items.extend(ticket_notifications(request.user, last_seen, now, limit=None))
    items.sort(key=lambda item: item["published_at"], reverse=True)

    events = scheduled_events(request.user, now)
    seen_events = set(request.session.get("fanous_seen_events", []))
    event_items = [event_notification(event) for event in events
                   if parse_datetime(event["starts_at"]) <= now + timedelta(hours=24)]
    seen_events.update(NotificationRead.objects.filter(user=request.user, key__in=[i["key"] for i in event_items])
                       .values_list("key", flat=True))
    for item in items:
        item["published_at"] = item["published_at"].isoformat()
        item["unread"] = True
    for item in event_items:
        item["unread"] = item["key"] not in seen_events
    items = event_items + items
    has_class_indicator = any(event["kind"] == "classroom" for event in events
                              if timezone.localtime(parse_datetime(event["starts_at"])).date() == timezone.localdate(now))
    feed = {
        "events": events, "notifications": items, "now": now.isoformat(),
        "unread_count": sum(item["unread"] for item in items),
        "user_id": request.user.pk,
    }

    role_title, role_message = ROLE_COPY.get(
        request.user.role,
        ("همراه فانوس", "هر قدم کوچک امروز، بخشی از یک مسیر روشن‌تر است."),
    )
    if request.user.is_superuser:
        role_title, role_message = ROLE_COPY[UserRole.ADMIN]

    return {
        "fanous_day_greeting": _day_greeting(),
        "fanous_role_title": role_title,
        "fanous_role_message": role_message,
        "unread_students": {i["student_id"] for i in items if i.get("student_id")},
        "fanous_notifications": items,
        "fanous_unread_count": feed["unread_count"],
        "fanous_has_class": has_class_indicator,
        "fanous_event_feed": feed,
    }
from .models import ModuleAvailability


def module_availability(request):
    states = {code: True for code, _label in ModuleAvailability.Code.choices}
    states.update(dict(ModuleAvailability.objects.values_list("code", "is_active")))
    return {
        "fanous_modules": states,
        "fanous_question_bank_active": states[ModuleAvailability.Code.QUESTION_BANK],
        "fanous_courses_active": states[ModuleAvailability.Code.COURSES],
        "fanous_quizzes_active": states[ModuleAvailability.Code.QUIZZES],
    }
