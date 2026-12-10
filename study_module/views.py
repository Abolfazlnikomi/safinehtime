from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from auth_module.models import UserRole

from .forms import StudySessionForm
from .models import StudySession
from .services import DEFAULT_PERIOD, PERIODS, duration_label, study_summary, subject_colors


def check_student(user):
    if user.role != UserRole.STUDENT:
        raise PermissionDenied
    return True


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
    return {key: form.cleaned_data[key] for key in ("subject", "studied_on", "duration_minutes")}


@login_required
@user_passes_test(check_student)
@require_http_methods(["GET", "POST"])
def edit(request, pk):
    session = get_object_or_404(StudySession, pk=pk, student=request.user)
    hours, minutes = divmod(session.duration_minutes, 60)
    form = StudySessionForm(
        request.POST if request.method == "POST" else None,
        initial={"subject": session.subject, "studied_on": session.studied_on, "hours": hours, "minutes": minutes},
    )
    if form.is_bound and form.is_valid():
        for key, value in session_values(form).items():
            setattr(session, key, value)
        session.save(update_fields=("subject", "studied_on", "duration_minutes"))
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
