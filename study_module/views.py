from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Max, Min, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.http import HttpResponse
from django.views.decorators.http import require_GET
from auth_module.decorators import role_required
from auth_module.models import Student, ProvinceTrustee
from counseling_module.services import search_students
from .export import study_workbook
from ticketing_module.models import ModerationStatus, Ticket, TicketAuditLog, TicketMessage, TicketQueue, TicketStatus, TicketType
from ticketing_module.services import consultant_matches_ticket_gender

from auth_module.models import UserRole

from .forms import StudyReportDateForm, StudySessionForm
from .models import StudySession
from .services import (
    DEFAULT_PERIOD, PERIODS, duration_label, period_sessions, persian_number,
    report_period_label, study_summary, subject_colors,
)


def check_student(user):
    if user.role != UserRole.STUDENT:
        raise PermissionDenied
    return True


def report_students(user):
    students = Student.objects.filter(user__role=UserRole.STUDENT).select_related("user", "field__grade__school__province")
    if user.is_superuser or user.role == UserRole.ADMIN:
        return students
    if user.role == UserRole.CONSULTANT:
        return students.filter(consultant_assignment__consultant=user)
    if user.role == UserRole.PROVINCE_TRUSTEE:
        return students.filter(field__grade__school__province_id__in=ProvinceTrustee.objects.filter(user=user).values("province_id"))
    return students.none()


REPORT_ROLES = (UserRole.ADMIN, UserRole.CONSULTANT, UserRole.PROVINCE_TRUSTEE)


@role_required(*REPORT_ROLES)
@require_GET
def reports(request):
    query = request.GET.get("q", "").strip()
    scope = report_students(request.user)
    students = search_students(scope, query)
    filters = []
    for key, label, path, title in (
        ("school", "مدرسه", "field__grade__school", "name"),
        ("grade", "پایه", "field__grade", "title"),
        ("field", "رشته", "field", "title"),
    ):
        # Grade and field IDs are specific to a school, even for identical titles.
        names = [f"{path}__{title}"]
        if key == "field":
            names.append("field__grade__title")
        if key != "school":
            names.append("field__grade__school__name")
        rows = scope.order_by(*names).values_list(f"{path}_id", *names).distinct()
        choices = [(str(pk), " · ".join(parts)) for pk, *parts in rows]
        selected = request.GET.get(key, "")
        if selected:
            students = students.filter(**{f"{path}_id": int(selected)}) if selected in dict(choices) else students.none()
        filters.append((key, label, selected, choices))
    period = request.GET.get("period", DEFAULT_PERIOD)
    if period not in PERIODS:
        period = DEFAULT_PERIOD
    today = timezone.localdate()
    dates = Q(user__study_sessions__studied_on__lte=today)
    if period != "all":
        dates &= Q(user__study_sessions__studied_on__gte=today - timedelta(days=int(period) - 1))
    students = students.annotate(
        total_minutes=Sum("user__study_sessions__duration_minutes", filter=dates, default=0)
    ).order_by("-total_minutes", "user__last_name", "user__first_name", "pk")
    bounds = students.aggregate(low=Min("total_minutes"), high=Max("total_minutes"))
    page = Paginator(students, 24).get_page(request.GET.get("page"))
    for student in page:
        total = student.total_minutes
        span = bounds["high"] - bounds["low"]
        position = (total - bounds["low"]) * 3
        if not total or position < span:
            student.level, student.level_title = "low", "کم"
        elif not span or position < 2 * span:
            student.level, student.level_title = "mid", "متوسط"
        else:
            student.level, student.level_title = "high", "زیاد"
        student.duration = duration_label(total)
    return render(request, "study_module/reports.html", {
        "students": page, "query": query, "filters": filters, "periods": PERIODS, "period": period,
        "minimum": duration_label(bounds["low"] or 0), "maximum": duration_label(bounds["high"] or 0),
    })


@role_required(*REPORT_ROLES)
@require_GET
def report_detail(request, student_id):
    student = get_object_or_404(report_students(request.user), pk=student_id)
    return _study_report(request, student)


@role_required(UserRole.ADMIN, UserRole.CONSULTANT)
@require_http_methods(["POST"])
@transaction.atomic
def day_ticket(request, student_id):
    student = get_object_or_404(report_students(request.user), pk=student_id)
    date_form = StudyReportDateForm(request.POST)
    content = request.POST.get("content", "").strip()
    if not date_form.is_valid() or not 1 <= len(content) <= 3000:
        messages.error(request, "تاریخ و متن تیکت را بررسی کنید.")
        return redirect("study_module:report_detail", student_id=student_id)
    day = date_form.cleaned_data["date"]
    if not StudySession.objects.filter(student=student.user, studied_on=day).exists():
        raise PermissionDenied
    from_consultant = request.user.role == UserRole.CONSULTANT and not request.user.is_superuser
    if from_consultant and not consultant_matches_ticket_gender(request.user, student):
        raise PermissionDenied
    ticket = Ticket.objects.create(
        student=student, study_date=day, ticket_type=TicketType.STUDY,
        title=f"گزارش مطالعهٔ {report_period_label('all', day)}",
        current_queue=TicketQueue.CONSULTANT if from_consultant else TicketQueue.ADMIN,
        current_assignee_user=request.user, status=TicketStatus.OPEN, is_private_consultation=True,
    )
    TicketMessage.objects.create(ticket=ticket, sender=request.user, content=content,
                                 moderation_status=ModerationStatus.APPROVED, is_approved_by_moderator=True)
    TicketAuditLog.objects.create(ticket=ticket, actor=request.user, action=TicketAuditLog.Action.CREATED,
                                  to_queue=ticket.current_queue, metadata={"study_date": day.isoformat()})
    return redirect("ticketing:detail", pk=ticket.pk)


@role_required(UserRole.STUDENT, allow_superuser=False)
@require_GET
def my_report(request):
    # Sessions belong to the account, even before a school profile is assigned.
    student = request.user.student_profiles.select_related("field__grade__school__province").first()
    return _study_report(request, student or Student(user=request.user), personal=True)


def _study_report(request, student, personal=False):
    period = request.GET.get("period", DEFAULT_PERIOD)
    if period not in PERIODS:
        period = DEFAULT_PERIOD
    date_form = StudyReportDateForm(request.GET if "date" in request.GET else None)
    selected_date = date_form.cleaned_data["date"] if date_form.is_valid() else None
    sessions = period_sessions(student.user, period, selected_date=selected_date)
    if not personal and request.GET.get("export") == "xlsx" and not date_form.errors:
        response = HttpResponse(
            study_workbook(student, sessions, period, selected_date=selected_date),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        filename_period = selected_date.isoformat() if selected_date else period
        response["Content-Disposition"] = f'attachment; filename="study-{student.pk or student.user_id}-{filename_period}.xlsx"'
        return response
    history = Paginator(sessions, 25).get_page(request.GET.get("page"))
    for session in history:
        session.duration_label = duration_label(session.duration_minutes)
    days = period_sessions(student.user, period).values("studied_on").annotate(
        minutes=Sum("duration_minutes"), session_count=Count("pk"),
    ).order_by("-studied_on")
    registered_days = Paginator(days, 12).get_page(request.GET.get("days_page"))
    for day in registered_days:
        day["date_label"] = report_period_label(period, day["studied_on"])
        day["duration"] = duration_label(day["minutes"])
        day["count_label"] = persian_number(day["session_count"])
    return render(request, "study_module/report_detail.html", {
        "student": student,
        "personal": personal,
        "history": history,
        "study_summary": study_summary(student.user, period, selected_date=selected_date),
        "period": period,
        "periods": PERIODS,
        "date_form": date_form,
        "selected_date": selected_date,
        "registered_days": registered_days,
        "can_ticket": not personal and (request.user.is_superuser or request.user.role in (UserRole.ADMIN, UserRole.CONSULTANT)),
    })


@login_required
@user_passes_test(check_student)
@require_http_methods(["GET", "POST"])
def index(request):
    student = request.user
    form = StudySessionForm(
        request.POST if request.method == "POST" else None,
        initial={"studied_on": timezone.localdate()},
    )
    if form.is_bound and form.is_valid():
        StudySession.objects.create(student=student, **session_values(form))
        messages.success(request, "جلسهٔ مطالعه ثبت شد.")
        return redirect("study_module:index")

    period = request.GET.get("period")
    if period not in PERIODS:
        period = DEFAULT_PERIOD
    history = Paginator(StudySession.objects.filter(student=student), 10).get_page(request.GET.get("page"))
    colors = subject_colors(student)
    for session in history:
        session.duration_label = duration_label(session.duration_minutes)
        session.color = colors.get(session.subject)

    return render(request, "study_module/index.html", {
        "form": form,
        "study_summary": study_summary(student, period, colors=colors),
        "period": period,
        "periods": PERIODS,
        "history": history,
    })


def session_values(form):
    return {key: form.cleaned_data[key] for key in ("subject", "description", "studied_on", "duration_minutes")}


@login_required
@user_passes_test(check_student)
@require_http_methods(["GET", "POST"])
def edit(request, pk):
    session = get_object_or_404(StudySession, pk=pk, student=request.user)
    hours, minutes = divmod(session.duration_minutes, 60)
    form = StudySessionForm(
        request.POST if request.method == "POST" else None,
        initial={"subject": session.subject, "description": session.description,
                 "studied_on": session.studied_on, "hours": hours, "minutes": minutes},
    )
    if form.is_bound and form.is_valid():
        for key, value in session_values(form).items():
            setattr(session, key, value)
        session.save(update_fields=session_values(form).keys())
        messages.success(request, "تغییرات جلسه ذخیره شد.")
        return redirect("study_module:index")
    return render(request, "study_module/manage.html", {"session": session, "form": form})


@login_required
@user_passes_test(check_student)
@require_http_methods(["GET", "POST"])
def delete(request, pk):
    session = get_object_or_404(StudySession, pk=pk, student=request.user)
    if request.method == "POST":
        session.delete()
        messages.success(request, "جلسهٔ مطالعه حذف شد.")
        return redirect("study_module:index")
    return render(request, "study_module/manage.html", {"session": session})
