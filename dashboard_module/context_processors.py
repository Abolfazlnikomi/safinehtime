from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from auth_module.models import UserRole
from blog_module.models import Post
from news_module.models import Article
from .schedule import event_notification, scheduled_events
from .models import NotificationRead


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
    raw_last_seen = request.session.get("fanous_content_seen_at")
    last_seen = parse_datetime(raw_last_seen) if raw_last_seen else None
    if last_seen is None:
        last_seen = request.user.date_joined - timedelta(days=7)
    if timezone.is_naive(last_seen):
        last_seen = timezone.make_aware(last_seen)

    reads = NotificationRead.objects.filter(user=request.user)
    from django.db.models.functions import Concat, Cast
    from django.db.models import CharField, Value

    posts = list(
        Post.published.filter(published_at__gt=last_seen)
        .annotate(notification_key=Concat(Value("blog:"), Cast("pk", CharField())))
        .exclude(notification_key__in=reads.filter(key__startswith="blog:").values("key"))
        .only("title", "slug", "published_at")
    )
    articles = list(
        Article.objects.published()
        .visible_to(request.user)
        .filter(published_at__gt=last_seen)
        .annotate(notification_key=Concat(Value("news:"), Cast("pk", CharField())))
        .exclude(notification_key__in=reads.filter(key__startswith="news:").values("key"))
        .only("title", "slug", "published_at")
    )
    items = [
        {
            "kind": "blog",
            "key": item.notification_key,
            "title": item.title,
            "published_at": item.published_at,
            "url": reverse("blog:post_detail", kwargs={"slug": item.slug}),
        }
        for item in posts
    ] + [
        {
            "kind": "news",
            "key": item.notification_key,
            "title": item.title,
            "published_at": item.published_at,
            "url": reverse("news_module:article_detail", kwargs={"slug": item.slug}),
        }
        for item in articles
    ]
    items.sort(key=lambda item: item["published_at"], reverse=True)

    events = scheduled_events(request.user, now)
    seen_events = set(request.session.get("fanous_seen_events", []))
    notification_events = scheduled_events(request.user, now, include_ended_since=request.user.date_joined)
    event_items = [
        event_notification(event, ended=parse_datetime(event["ends_at"]) <= now)
        for event in notification_events
    ]
    seen_events.update(reads.filter(key__startswith="classroom-").values_list("key", flat=True))
    seen_events.update(reads.filter(key__startswith="quiz-").values_list("key", flat=True))
    seen_events = {key.rsplit(":", 1)[0] if key.endswith((":live", ":upcoming")) else key for key in seen_events}
    for item in items:
        item["published_at"] = item["published_at"].isoformat()
        item["unread"] = True
    for item in event_items:
        item["unread"] = item["key"] not in seen_events
    items = [item for item in event_items if item["unread"]] + items
    from ticketing_module.services import unread_messages_for

    for message in unread_messages_for(request.user).select_related("ticket__student").order_by("-pk"):
        items.append({
            "kind": "ticket", "key": message.notification_key, "unread": True,
            "title": message.ticket.title, "description": "پیام تازه در تیکت",
            "url": reverse("ticketing:detail", args=[message.ticket_id]),
            "student_id": message.ticket.student_id if message.sender_id == message.ticket.student.user_id else None,
        })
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
