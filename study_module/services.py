from datetime import timedelta
from hashlib import blake2s

from django.db.models import Count, Sum
from django.utils import timezone

from .models import StudySession


PERIODS = {"7": "۷ روز اخیر", "30": "۳۰ روز اخیر", "all": "همهٔ زمان‌ها"}
DEFAULT_PERIOD = "7"
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def persian_number(value):
    return str(value).translate(PERSIAN_DIGITS)


def duration_label(duration):
    hours, minutes = divmod(duration, 60)
    parts = []
    if hours:
        parts.append(f"{persian_number(hours)} ساعت")
    if minutes or not hours:
        parts.append(f"{persian_number(minutes)} دقیقه")
    return " و ".join(parts)


def subject_color(subject):
    digest = blake2s(subject.encode(), digest_size=3).digest()
    hue = int.from_bytes(digest[:2], "big") % 360
    saturation = 69 + digest[2] % 18
    lightness = 43 + digest[2] % 12
    return f"hsl({hue} {saturation}% {lightness}%)"


def study_summary(student, period=DEFAULT_PERIOD):
    today = timezone.localdate()
    sessions = StudySession.objects.filter(student=student, studied_on__lte=today)
    if period != "all":
        start = today - timedelta(days=int(period) - 1)
        sessions = sessions.filter(studied_on__gte=start)

    rows = list(sessions.values("subject").annotate(
        minutes=Sum("duration_minutes"), sessions=Count("pk"),
    ).order_by("-minutes", "subject"))
    total = sum(row["minutes"] for row in rows)
    subject_max = rows[0]["minutes"] if rows else 1
    position = 0
    segments = []
    for row in rows:
        color = subject_color(row["subject"])
        end = position + row["minutes"]
        segments.append(f"{color} {position / total:.6%} {end / total:.6%}")
        row.update(
            color=color,
            duration=duration_label(row["minutes"]),
            share=persian_number(round(row["minutes"] * 100 / total)),
            height=f"{row['minutes'] / subject_max:.6%}",
        )
        position = end
    return {
        "period": PERIODS[period],
        "total": duration_label(total),
        "subject_count": persian_number(len(rows)),
        "session_count": persian_number(sum(row["sessions"] for row in rows)),
        "rows": rows,
        "segments": ", ".join(segments),
    }
