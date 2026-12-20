from datetime import timedelta

import jdatetime
from django.db.models import Count, Sum
from django.utils import timezone

from .models import StudySession


PERIODS = {"7": "۷ روز اخیر", "30": "۳۰ روز اخیر", "all": "همهٔ زمان‌ها"}
DEFAULT_PERIOD = "7"
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
SUBJECT_PALETTE = (
    "#7c3aed", "#f43f5e", "#2563eb", "#ea850c", "#0d9488",
    "#c026d3", "#0891b2", "#84a91b", "#4f46e5", "#db571c",
)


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


def subject_colors(student):
    subjects = StudySession.objects.filter(student=student).order_by("subject").values_list("subject", flat=True).distinct()
    return {
        subject: SUBJECT_PALETTE[index % len(SUBJECT_PALETTE)]
        for index, subject in enumerate(subjects)
    }


def period_sessions(student, period, *, selected_date=None):
    today = timezone.localdate()
    sessions = StudySession.objects.filter(student=student, studied_on__lte=today)
    if selected_date is not None:
        return sessions.filter(studied_on=selected_date)
    if period != "all":
        start = today - timedelta(days=int(period) - 1)
        sessions = sessions.filter(studied_on__gte=start)

    return sessions


def report_period_label(period, selected_date=None):
    if selected_date is not None:
        jalali_date = jdatetime.date.fromgregorian(date=selected_date).strftime("%Y/%m/%d")
        return persian_number(jalali_date)
    return PERIODS[period]


def study_summary(student, period=DEFAULT_PERIOD, *, colors=None, selected_date=None):
    sessions = period_sessions(student, period, selected_date=selected_date)
    rows = list(sessions.values("subject").annotate(
        minutes=Sum("duration_minutes"), sessions=Count("pk"),
    ).order_by("-minutes", "subject"))
    if colors is None:
        colors = subject_colors(student) if rows else {}
    total = sum(row["minutes"] for row in rows)
    subject_max = rows[0]["minutes"] if rows else 1
    position = 0
    segments = []
    for row in rows:
        color = colors.get(row["subject"], SUBJECT_PALETTE[0])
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
        "period": report_period_label(period, selected_date),
        "total": duration_label(total),
        "subject_count": persian_number(len(rows)),
        "session_count": persian_number(sum(row["sessions"] for row in rows)),
        "rows": rows,
        "segments": ", ".join(segments),
    }
