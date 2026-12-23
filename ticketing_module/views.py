from django.http import FileResponse, Http404, JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.cache import never_cache
from dashboard_module.models import NotificationRead
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from auth_module.decorators import role_required
from auth_module.models import UserRole

from .forms import (
    ModerationForm,
    ReferralForm,
    TicketCreateForm,
    TicketEditForm,
    TicketMessageForm,
)
from .models import (
    ModerationStatus,
    Ticket,
    TicketAuditLog,
    TicketMessage,
    TicketQueue,
    TicketStatus,
    TicketType,
)
from .services import (
    STAFF_ROLES,
    can_close_ticket,
    close_inactive_tickets,
    close_ticket as mark_closed,
    can_access_ticket,
    route_after_initial_approval,
    student_profile_for,
    visible_tickets_for,
)


ALL_ROLES = (
    UserRole.STUDENT,
    UserRole.CONSULTANT,
    UserRole.PROVINCE_TRUSTEE,
    UserRole.CONTENT_MODERATOR,
    UserRole.ADMIN,
)


@role_required(*ALL_ROLES)
@never_cache
def ticket_attachment(request, name):
    from pathlib import Path
    from mimetypes import guess_type

    items = TicketMessage.objects.select_related("ticket__student__user").filter(
        attachment="ticket_attachments/" + name, ticket__in=visible_tickets_for(request.user)
    )
    item = items.first()
    if not item or not can_access_ticket(request.user, item.ticket) or item.video_expired:
        raise Http404
    reviewer = request.user.is_superuser or request.user.role in (UserRole.ADMIN, UserRole.CONTENT_MODERATOR)
    if not reviewer and item.sender_id != request.user.pk and (
        item.moderation_status != ModerationStatus.APPROVED or item.is_internal
    ):
        raise Http404
    try:
        stream = item.attachment.open("rb")
    except FileNotFoundError:
        raise Http404
    mime = guess_type(name)[0] or "application/octet-stream"
    if item.media_kind == "audio":
        mime = {".webm": "audio/webm", ".m4a": "audio/mp4", ".mp4": "audio/mp4",
                ".opus": "audio/ogg"}.get(Path(name).suffix.lower(), mime)
    inline = mime.startswith(("audio/", "video/")) or mime in ("image/jpeg", "image/png", "image/webp", "image/gif")
    response = FileResponse(stream, content_type=mime, as_attachment=not inline, filename=Path(name).name)
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _has_attachment(file_value):
    """
    تشخیص وجود فایل واقعی.
    برای UploadedFile و FieldFile هر دو قابل استفاده است.
    """
    return bool(file_value and getattr(file_value, "name", file_value))


def _approve_text_message(message, reviewer=None):
    """
    پیام بدون فایل مستقیماً تأیید می‌شود.
    """
    message.moderation_status = ModerationStatus.APPROVED
    message.is_approved_by_moderator = True

    if reviewer is not None:
        message.reviewed_by = reviewer
        message.reviewed_at = timezone.now()


def _set_ticket_after_direct_text_message(ticket, sender):
    """
    پیام متنی پس از تأیید مستقیم، تیکت را از حالت انتظار ناظر خارج می‌کند.
    پیام مشاور به‌عنوان پاسخ داده‌شده ثبت می‌شود.
    پیام سایر کاربران باعث باز بودن تیکت می‌شود.
    """
    if getattr(sender, "role", None) == UserRole.CONSULTANT:
        ticket.status = TicketStatus.RESOLVED
    elif ticket.status == TicketStatus.PENDING_APPROVAL:
        ticket.status = TicketStatus.OPEN

    ticket.save(update_fields=["status", "updated_at"])


@role_required(UserRole.ADMIN, UserRole.CONSULTANT)
@require_POST
@transaction.atomic
def edit_message(request, message_id):
    message = get_object_or_404(TicketMessage.objects.select_for_update(), pk=message_id)
    ticket = Ticket.objects.select_for_update().get(pk=message.ticket_id)
    if ticket.status == TicketStatus.CLOSED:
        raise PermissionDenied
    if (message.sender_id != request.user.pk or message.moderation_status == ModerationStatus.REJECTED
            or not can_access_ticket(request.user, ticket)):
        raise PermissionDenied
    content = request.POST.get("content", "").strip()
    if not content:
        messages.error(request, "متن پیام نمی‌تواند خالی باشد.")
    elif content != message.content:
        message.content = content
        message.edited_at = timezone.now()
        message.save(update_fields=["content", "edited_at"])
        ticket.save(update_fields=["updated_at"])
        TicketAuditLog.objects.create(ticket=ticket, actor=request.user,
                                      action=TicketAuditLog.Action.MESSAGE_EDITED,
                                      metadata={"message_id": message.pk})
        messages.success(request, "متن پیام ویرایش شد.")
    return redirect("ticketing:detail", pk=ticket.pk)


@role_required(*ALL_ROLES)
def ticket_list(request):
    close_inactive_tickets()
    tickets = visible_tickets_for(request.user)

    student_id = request.GET.get("student", "")
    if student_id.isdecimal() and len(student_id) < 19:
        tickets = tickets.filter(student_id=student_id)
    status = request.GET.get("status")
    ticket_type = request.GET.get("type")

    if status in TicketStatus.values:
        tickets = tickets.filter(status=status)

    if ticket_type:
        tickets = tickets.filter(ticket_type=ticket_type)

    return render(
        request,
        "ticketing_module/ticket_list.html",
        {
            "tickets": tickets,
            "status_choices": TicketStatus.choices,
            "selected_status": status,
            "selected_type": ticket_type,
        },
    )


def staff_ticket_create(request):
    from .forms import StaffTicketForm

    from django.core.paginator import Paginator

    initial = request.GET.dict()
    initial["recipient"] = request.GET.get("student", "")
    form = StaffTicketForm(request.POST if request.method == "POST" else None, request.FILES or None,
                           actor=request.user, initial=initial)
    if form.is_valid():
        data = form.cleaned_data
        broadcast = data["recipient"] == "all"
        recipients = form.recipients
        queue = TicketQueue.ADMIN if request.user.is_superuser or request.user.role == UserRole.ADMIN else TicketQueue.CONSULTANT
        with transaction.atomic():
            tickets = Ticket.objects.bulk_create([
                Ticket(student=s, title=data["title"], status=TicketStatus.OPEN, ticket_type=data["ticket_type"],
                       custom_topic=data["custom_topic"] if form.custom else "",
                       subject_id=form.subjects.get(s.field_id),
                       is_private_consultation=True, current_queue=queue, current_assignee_user=request.user)
                for s in recipients
            ])
            outgoing = [
                TicketMessage(ticket=t, sender=request.user, content=data["content"],
                              media_kind=form.media_kind,
                              moderation_status=ModerationStatus.APPROVED, is_approved_by_moderator=True)
                for t in tickets
            ]
            upload = data["attachment"]
            if upload:
                outgoing[0].attachment.save(upload.name, upload, save=False)
                for message in outgoing[1:]:
                    message.attachment = outgoing[0].attachment.name
            TicketMessage.objects.bulk_create(outgoing)
            TicketAuditLog.objects.bulk_create([
                TicketAuditLog(ticket=t, actor=request.user, action=TicketAuditLog.Action.CREATED,
                               to_queue=queue, metadata={"broadcast": broadcast}) for t in tickets
            ])
        messages.success(request, f"پیام برای {len(tickets)} دانش‌آموز ارسال شد.")
        return redirect("ticketing:list") if broadcast else redirect("ticketing:detail", pk=tickets[0].pk)
    page = Paginator(form.students, 8).get_page(request.GET.get("page"))
    selected = form["recipient"].value() or ""
    picked = None
    if selected.isdecimal() and len(selected) < 19:
        picked = form.students.filter(pk=selected).first()
    context = {
        "form": form, "page": page, "picked": picked,
        "count": form.students.values("user_id").distinct().count(),
        "audience": form.audience,
    }
    if request.method == "GET" and request.GET.get("picker") == "1":
        return render(request, "ticketing_module/_recipients.html", context)
    return render(request, "ticketing_module/staff_create.html", context)


@role_required(UserRole.STUDENT, UserRole.ADMIN, UserRole.CONSULTANT)
@never_cache
def ticket_create(request):
    if request.user.is_superuser or request.user.role != UserRole.STUDENT:
        return staff_ticket_create(request)
    student = student_profile_for(request.user)

    if not student:
        messages.error(request, "پروفایل دانش‌آموزی شما کامل نشده است.")
        return redirect("ticketing:list")

    if request.method == "POST":
        form = TicketCreateForm(
            request.POST,
            request.FILES,
            student=student,
        )

        if form.is_valid():
            content = form.cleaned_data["content"]
            attachment = form.cleaned_data.get("attachment")
            technical_issue = form.cleaned_data.get("technical_issue")
            is_private = form.cleaned_data.get("is_private_consultation", False)
            has_attachment = _has_attachment(attachment)

            # الصاق مشخصه نوع اشکال فنی به ابتدای متن پیام جهت وضوح بیشتر
            if form.cleaned_data.get("ticket_type") == TicketType.TECHNICAL and technical_issue:
                issue_label = dict(TicketCreateForm.TECHNICAL_ISSUES).get(technical_issue, technical_issue)
                content = f"[نوع اشکال فنی: {issue_label}]\n\n{content}"

            with transaction.atomic():
                ticket = form.save(commit=False)
                ticket.student = student
                ticket.is_private_consultation = is_private

                if has_attachment:
                    # فقط تیکت دارای فایل برای ناظر ارسال می‌شود.
                    from dashboard_module.models import RoleAvailability
                    ticket.current_queue = TicketQueue.MODERATOR if RoleAvailability.enabled(UserRole.CONTENT_MODERATOR) else TicketQueue.ADMIN
                    ticket.status = TicketStatus.PENDING_APPROVAL
                else:
                    # تیکت متنی مستقیماً وارد جریان پاسخ‌گویی می‌شود.
                    ticket.status = TicketStatus.OPEN

                ticket.save()

                ticket_message = TicketMessage(
                    ticket=ticket,
                    sender=request.user,
                    content=content,
                    attachment=attachment,
                )

                if has_attachment:
                    ticket_message.moderation_status = ModerationStatus.PENDING
                    ticket_message.is_approved_by_moderator = False
                else:
                    _approve_text_message(ticket_message)

                ticket_message.save()

                metadata = {
                    "is_private": is_private,
                    "has_attachment": has_attachment,
                }
                if technical_issue:
                    metadata["technical_issue"] = technical_issue

                if has_attachment:
                    TicketAuditLog.objects.create(
                        ticket=ticket,
                        actor=request.user,
                        action=TicketAuditLog.Action.CREATED,
                        to_queue=TicketQueue.MODERATOR,
                        description="ثبت تیکت دارای پیوست و ارسال برای ناظر محتوا",
                        metadata=metadata,
                    )
                    success_message = "تیکت ثبت شد. فایل پیوست پس از بررسی ناظر نمایش داده می‌شود."
                else:
                    # متن بدون فایل مستقیم مسیردهی می‌شود
                    route_after_initial_approval(ticket, request.user)

                    TicketAuditLog.objects.create(
                        ticket=ticket,
                        actor=request.user,
                        action=TicketAuditLog.Action.CREATED,
                        to_queue=ticket.current_queue,
                        description="ثبت تیکت متنی و ارسال مستقیم بدون نیاز به ناظر",
                        metadata=metadata,
                    )
                    success_message = "تیکت با موفقیت ایجاد و ارسال شد."

            messages.success(request, success_message)
            return redirect("ticketing:detail", pk=ticket.pk)

    else:
        form = TicketCreateForm(student=student)

    return render(
        request,
        "ticketing_module/ticket_form.html",  # ✅ اصلاح شد
        {"form": form},
    )


def _visible_messages(ticket, user):
    from .services import visible_messages_for

    return visible_messages_for(ticket, user)


@role_required(*ALL_ROLES)
@never_cache
def ticket_detail(request, pk):
    if request.GET.get("live") != "1":
        close_inactive_tickets(Ticket.objects.filter(pk=pk))
    ticket = get_object_or_404(
        Ticket.objects.select_related(
            "student__user",
            "student__field__grade__school__province",
            "subject",
            "current_assignee_user",
        ),
        pk=pk,
    )

    if not can_access_ticket(request.user, ticket):
        raise PermissionDenied("این تیکت در محدوده دسترسی شما نیست.")

    live = request.GET.get("live") == "1"
    version = ticket.updated_at.isoformat()
    if live and request.GET.get("version") == version:
        return JsonResponse({"version": version})
    thread = list(_visible_messages(ticket, request.user).order_by("created_at", "pk"))
    NotificationRead.record(request.user, (f"ticket:{m.pk}" for m in thread if m.sender_id != request.user.pk))
    thread_context = {
        "ticket": ticket, "ticket_messages": thread, "version": version,
        "can_edit_messages": ticket.status != TicketStatus.CLOSED and (
            request.user.is_superuser or request.user.role in (UserRole.ADMIN, UserRole.CONSULTANT)),
        "can_moderate": ticket.status != TicketStatus.CLOSED and (
            request.user.is_superuser or request.user.role in (UserRole.ADMIN, UserRole.CONTENT_MODERATOR)),
    }
    if live:
        return JsonResponse({"version": version, "closed": ticket.status == TicketStatus.CLOSED,
                             "html": render_to_string("ticketing_module/_thread.html", thread_context, request=request)})
    previous_tickets = Ticket.objects.none()

    if request.user.role in STAFF_ROLES or request.user.is_superuser:
        previous_tickets = (
            visible_tickets_for(request.user).filter(
                student=ticket.student,
                subject=ticket.subject,
            )
            .exclude(pk=ticket.pk)
            .order_by("-created_at")[:10]
        )

    can_edit = (
        not ticket.is_private_consultation
        and (
            request.user.is_superuser
            or request.user.role
            in {
                UserRole.PROVINCE_TRUSTEE,
                UserRole.ADMIN,
            }
        )
    )

    can_refer = (
        not ticket.is_private_consultation
        and (
            request.user.is_superuser
            or request.user.role
            in {
                UserRole.CONSULTANT,
                UserRole.PROVINCE_TRUSTEE,
                UserRole.ADMIN,
            }
        )
    )

    return render(
        request,
        "ticketing_module/ticket_detail.html",
        {
            "ticket": ticket,
            "can_close": can_close_ticket(request.user, ticket),
            **thread_context,
            "message_form": TicketMessageForm(),
            "referral_form": ReferralForm(
                actor=request.user,
                ticket=ticket,
            ),
            "edit_form": TicketEditForm(instance=ticket),
            "previous_tickets": previous_tickets,
            "can_edit": can_edit and ticket.status != TicketStatus.CLOSED,
            "can_refer": can_refer and ticket.status != TicketStatus.CLOSED,
            "can_view_student_academic_details": (
                request.user.role != UserRole.CONSULTANT
            ),
        },
    )


@role_required(*ALL_ROLES)
@require_POST
@transaction.atomic
def close_ticket(request, pk):
    ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk)
    if not can_close_ticket(request.user, ticket):
        raise PermissionDenied
    mark_closed(ticket, request.user)
    return redirect("ticketing:detail", pk=pk)


@role_required(*ALL_ROLES)
@transaction.atomic
def add_message(request, pk):
    if request.method != "POST":
        raise PermissionDenied

    close_inactive_tickets(Ticket.objects.filter(pk=pk))
    ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk)

    if not can_access_ticket(request.user, ticket):
        raise PermissionDenied

    ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if ticket.status == TicketStatus.CLOSED:
        if ajax:
            return JsonResponse({"error": "این تیکت بسته شده است."}, status=409)
        messages.error(
            request,
            "برای تیکت بسته‌شده نمی‌توان پیام فرستاد.",
        )
        return redirect("ticketing:detail", pk=pk)

    form = TicketMessageForm(
        request.POST,
        request.FILES,
    )

    if form.is_valid():
        with transaction.atomic():
            item = form.save(commit=False)
            item.ticket = ticket
            item.sender = request.user

            has_attachment = _has_attachment(item.attachment)

            if has_attachment:
                # هر نوع فایل، فارغ از نقش فرستنده، باید به ناظر برود.
                item.moderation_status = ModerationStatus.PENDING
                item.is_approved_by_moderator = False
                item.reviewed_by = None
                item.reviewed_at = None

                item.save()

                ticket.status = TicketStatus.PENDING_APPROVAL
                ticket.save(
                    update_fields=[
                        "status",
                        "updated_at",
                    ]
                )

                audit_description = "پیام دارای تصویر یا فایل در انتظار بررسی ناظر"
                success_message = "پیام دارای فایل ارسال شد و پس از تأیید ناظر نمایش داده می‌شود."
            else:
                # پیام متنی مستقیم تأیید می‌شود و به ناظر نمی‌رود.
                _approve_text_message(item)
                item.save()

                _set_ticket_after_direct_text_message(
                    ticket,
                    request.user,
                )

                audit_description = "پیام متنی تأییدشده و ارسال مستقیم"
                success_message = "پیام متنی با موفقیت ارسال شد."

            TicketAuditLog.objects.create(
                ticket=ticket,
                actor=request.user,
                action=TicketAuditLog.Action.MESSAGE_SENT,
                description=audit_description,
                metadata={
                    "has_attachment": has_attachment,
                    "moderation_required": has_attachment,
                },
            )

        if ajax:
            return JsonResponse({"notice": success_message})
        messages.success(request, success_message)
    else:
        error = next(iter(form.errors.values()))[0]
        if ajax:
            return JsonResponse({"error": error}, status=400)
        messages.error(request, error)

    return redirect("ticketing:detail", pk=pk)


@role_required(
    UserRole.CONTENT_MODERATOR,
    UserRole.ADMIN,
)
def moderation_queue(request):
    pending = (
        TicketMessage.objects.filter(
            moderation_status=ModerationStatus.PENDING,
            ticket__in=visible_tickets_for(request.user),
        )
        .exclude(ticket__status=TicketStatus.CLOSED)
        .select_related(
            "ticket__student__user",
            "ticket__subject",
            "sender",
        )
        .order_by("created_at")
    )

    return render(
        request,
        "ticketing_module/moderation_queue.html",
        {
            "pending_messages": pending,
        },
    )


@role_required(
    UserRole.CONTENT_MODERATOR,
    UserRole.ADMIN,
)
@transaction.atomic
def moderate_message(request, message_id):
    if request.method != "POST":
        raise PermissionDenied

    item = get_object_or_404(
        TicketMessage.objects.select_for_update().select_related(
            "ticket",
            "sender",
        ),
        pk=message_id,
    )

    if item.ticket.status == TicketStatus.CLOSED or not can_access_ticket(request.user, item.ticket):
        raise PermissionDenied

    form = ModerationForm(request.POST)

    if form.is_valid() and item.moderation_status == ModerationStatus.PENDING:
        approved = form.cleaned_data["decision"] == "approve"

        with transaction.atomic():
            item.moderation_status = (
                ModerationStatus.APPROVED
                if approved
                else ModerationStatus.REJECTED
            )
            item.is_approved_by_moderator = approved
            item.reviewed_by = request.user
            item.reviewed_at = timezone.now()
            item.review_note = form.cleaned_data["note"]

            item.save(
                update_fields=[
                    "moderation_status",
                    "is_approved_by_moderator",
                    "reviewed_by",
                    "reviewed_at",
                    "review_note",
                ]
            )

            TicketAuditLog.objects.create(
                ticket=item.ticket,
                actor=request.user,
                action=(
                    TicketAuditLog.Action.APPROVED
                    if approved
                    else TicketAuditLog.Action.REJECTED
                ),
                description=form.cleaned_data["note"],
                metadata={
                    "message_id": item.pk,
                    "has_attachment": _has_attachment(item.attachment),
                },
            )

            if approved:
                first_message = (
                    item.ticket.messages
                    .order_by("created_at")
                    .first()
                )

                if first_message and first_message.pk == item.pk:
                    route_after_initial_approval(
                        item.ticket,
                        request.user,
                    )
                elif item.sender.role == UserRole.CONSULTANT:
                    item.ticket.status = TicketStatus.RESOLVED
                    item.ticket.save(
                        update_fields=[
                            "status",
                            "updated_at",
                        ]
                    )
                else:
                    item.ticket.status = TicketStatus.OPEN
                    item.ticket.save(
                        update_fields=[
                            "status",
                            "updated_at",
                        ]
                    )
            else:
                # تیکت پس از رد فایل در وضعیت باز می‌ماند
                item.ticket.status = TicketStatus.OPEN
                item.ticket.save(
                    update_fields=[
                        "status",
                        "updated_at",
                    ]
                )

        messages.success(request, "نتیجه بررسی ثبت شد.")

    return redirect(
        "ticketing:detail",
        pk=item.ticket_id,
    )


@role_required(
    UserRole.CONSULTANT,
    UserRole.PROVINCE_TRUSTEE,
    UserRole.ADMIN,
)
@transaction.atomic
def refer_ticket(request, pk):
    if request.method != "POST":
        raise PermissionDenied

    close_inactive_tickets(Ticket.objects.filter(pk=pk))
    ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk)

    if ticket.status == TicketStatus.CLOSED or ticket.is_private_consultation or not can_access_ticket(request.user, ticket):
        raise PermissionDenied

    form = ReferralForm(
        request.POST,
        actor=request.user,
        ticket=ticket,
    )

    if form.is_valid():
        old_queue = ticket.current_queue
        old_user = ticket.current_assignee_user

        with transaction.atomic():
            ticket.current_queue = form.cleaned_data["queue"]
            ticket.current_assignee_user = form.cleaned_data["assignee"]
            ticket.status = TicketStatus.IN_PROGRESS

            ticket.save(
                update_fields=[
                    "current_queue",
                    "current_assignee_user",
                    "status",
                    "updated_at",
                ]
            )

            TicketAuditLog.objects.create(
                ticket=ticket,
                actor=request.user,
                action=TicketAuditLog.Action.REFERRED,
                from_queue=old_queue,
                to_queue=ticket.current_queue,
                from_user=old_user,
                to_user=ticket.current_assignee_user,
                description=form.cleaned_data["note"],
            )

        messages.success(
            request,
            "تیکت با موفقیت ارجاع شد.",
        )
    else:
        messages.error(
            request,
            "اطلاعات ارجاع معتبر نیست.",
        )

    return redirect(
        "ticketing:detail",
        pk=pk,
    )


@role_required(
    UserRole.PROVINCE_TRUSTEE,
    UserRole.ADMIN,
)
@transaction.atomic
def edit_ticket(request, pk):
    if request.method != "POST":
        raise PermissionDenied

    close_inactive_tickets(Ticket.objects.filter(pk=pk))
    ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk)

    if not can_access_ticket(request.user, ticket):
        raise PermissionDenied

    if ticket.is_private_consultation or ticket.status == TicketStatus.CLOSED:
        raise PermissionDenied
    old_type = ticket.ticket_type
    old_subject = ticket.subject
    old_status = ticket.status

    form = TicketEditForm(
        request.POST,
        instance=ticket,
    )

    if form.is_valid():
        with transaction.atomic():
            ticket = form.save()
            if ticket.status == TicketStatus.CLOSED:
                mark_closed(ticket, request.user)

            if old_type != ticket.ticket_type:
                TicketAuditLog.objects.create(
                    ticket=ticket,
                    actor=request.user,
                    action=TicketAuditLog.Action.TYPE_CHANGED,
                    description=f"{old_type} ← {ticket.ticket_type}",
                )

            if old_subject != ticket.subject:
                TicketAuditLog.objects.create(
                    ticket=ticket,
                    actor=request.user,
                    action=TicketAuditLog.Action.SUBJECT_CHANGED,
                    description=f"{old_subject or '-'} ← {ticket.subject or '-'}",
                )

            if old_status != ticket.status:
                TicketAuditLog.objects.create(
                    ticket=ticket,
                    actor=request.user,
                    action=TicketAuditLog.Action.STATUS_CHANGED,
                    description=f"{old_status} ← {ticket.status}",
                )

        messages.success(
            request,
            "اطلاعات تیکت و تاریخچه تغییرات ثبت شد.",
        )
    else:
        messages.error(
            request,
            "اطلاعات تیکت معتبر نیست.",
        )

    return redirect(
        "ticketing:detail",
        pk=pk,
    )
