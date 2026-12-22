from datetime import timedelta

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from auth_module.models import Consultant, ProvinceTrustee, UserRole

from .models import (
    ModerationStatus,
    Ticket,
    TicketAuditLog,
    TicketMessage,
    TicketQueue,
    TicketStatus,
    TicketType,
)


STAFF_ROLES = {
    UserRole.CONSULTANT,
    UserRole.PROVINCE_TRUSTEE,
    UserRole.CONTENT_MODERATOR,
    UserRole.ADMIN,
}


def student_profile_for(user):
    return user.student_profiles.select_related(
        "field__grade__school__province"
    ).first()


def consultant_scope_ids(user, student, subject, psychology=False):
    scopes = Consultant.objects.filter(consultant=user).prefetch_related("accesses")
    ids = []
    for scope in scopes:
        if not scope.matches_ticket_gender(student):
            continue
        if psychology:
            if scope.can_answer_psychology:
                ids.append(scope.pk)
        elif scope.matches_student(student, subject):
            ids.append(scope.pk)
    return ids


def consultant_matches_ticket_gender(user, student):
    scopes = list(Consultant.objects.filter(consultant=user))
    return not scopes or any(scope.matches_ticket_gender(student) for scope in scopes)


def consultant_can_access(user, ticket):
    if ticket.current_assignee_user_id:
        return ticket.current_assignee_user_id == user.id and consultant_matches_ticket_gender(user, ticket.student)
    if ticket.current_queue != TicketQueue.CONSULTANT:
        return False
    if ticket.ticket_type == TicketType.LESSON:
        assigned = getattr(ticket.student, "consultant_assignment", None)
        if assigned and assigned.consultant.is_active:
            return assigned.consultant_id == user.pk and consultant_matches_ticket_gender(user, ticket.student)
    return bool(
        consultant_scope_ids(
            user,
            ticket.student,
            ticket.subject,
            psychology=ticket.ticket_type == TicketType.PSYCHOLOGY,
        )
    )


def trustee_can_access(user, ticket):
    return ProvinceTrustee.objects.filter(
        user=user, province_id=ticket.province.id
    ).exists()


def can_access_ticket(user, ticket):
    if user.is_superuser or user.role == UserRole.ADMIN:
        return True
    if user.role == UserRole.CONTENT_MODERATOR:
        return user.matches_moderation_gender(ticket.student)
    if ticket.is_private_consultation:
        if user.role == UserRole.STUDENT:
            return ticket.student.user_id == user.id
        if user.role == UserRole.CONSULTANT:
            return (
                ticket.current_queue == TicketQueue.CONSULTANT
                and ticket.current_assignee_user_id == user.id
                and consultant_matches_ticket_gender(user, ticket.student)
            )
        return False
    if user.role == UserRole.STUDENT:
        return ticket.student.user_id == user.id
    if user.role == UserRole.PROVINCE_TRUSTEE:
        return trustee_can_access(user, ticket)
    if user.role == UserRole.CONSULTANT:
        return consultant_can_access(user, ticket)
    return False


def visible_tickets_for(user):
    queryset = Ticket.objects.select_related(
        "student__user",
        "student__field__grade__school__province",
        "subject",
        "current_assignee_user",
        "student__consultant_assignment__consultant",
    )
    if user.is_superuser or user.role == UserRole.ADMIN:
        return queryset
    if user.role == UserRole.CONTENT_MODERATOR:
        if user.moderation_student_gender == user.ModerationStudentGender.BOTH:
            return queryset
        return queryset.filter(student__user__gender=user.moderation_student_gender)
    if user.role == UserRole.STUDENT:
        return queryset.filter(student__user=user)
    if user.role == UserRole.PROVINCE_TRUSTEE:
        provinces = ProvinceTrustee.objects.filter(user=user).values("province_id")
        return queryset.filter(
            student__field__grade__school__province_id__in=provinces,
            is_private_consultation=False,
        )
    if user.role == UserRole.CONSULTANT:
        private_ids = [
            ticket.pk
            for ticket in queryset.filter(
                is_private_consultation=True,
                current_queue=TicketQueue.CONSULTANT,
                current_assignee_user=user,
            )
            if can_access_ticket(user, ticket)
        ]
        candidate_ids = []
        for ticket in queryset.filter(
            Q(current_queue=TicketQueue.CONSULTANT) | Q(current_assignee_user=user),
            is_private_consultation=False,
        ):
            if consultant_can_access(user, ticket):
                candidate_ids.append(ticket.pk)
        return queryset.filter(Q(pk__in=candidate_ids) | Q(pk__in=private_ids))
    return queryset.none()


def visible_messages_for(ticket, user):
    messages = ticket.messages.select_related('sender', 'reviewed_by')
    if user.is_superuser or user.role in {
        UserRole.CONTENT_MODERATOR, UserRole.PROVINCE_TRUSTEE, UserRole.ADMIN,
    }:
        return messages
    return messages.filter(
        Q(sender=user) | Q(moderation_status=ModerationStatus.APPROVED, is_internal=False)
    )


def route_after_initial_approval(ticket, actor):
    if ticket.is_private_consultation:
        queue = TicketQueue.CONSULTANT
    elif ticket.ticket_type == TicketType.TECHNICAL:
        queue = TicketQueue.TRUSTEE
    else:
        queue = TicketQueue.CONSULTANT
    from dashboard_module.models import RoleAvailability
    target_role = {TicketQueue.CONSULTANT: UserRole.CONSULTANT, TicketQueue.TRUSTEE: UserRole.PROVINCE_TRUSTEE}[queue]
    if not RoleAvailability.enabled(target_role):
        queue = TicketQueue.ADMIN
    old_queue = ticket.current_queue
    ticket.current_queue = queue
    if not ticket.is_private_consultation:
        ticket.current_assignee_user = None
        if ticket.ticket_type == TicketType.LESSON and queue == TicketQueue.CONSULTANT:
            assigned = getattr(ticket.student, "consultant_assignment", None)
            if assigned and assigned.consultant.is_active:
                if consultant_matches_ticket_gender(assigned.consultant, ticket.student):
                    ticket.current_assignee_user = assigned.consultant
                else:
                    ticket.current_queue = queue = TicketQueue.ADMIN
    ticket.status = TicketStatus.OPEN
    ticket.save(update_fields=["current_queue", "current_assignee_user", "status", "updated_at"])
    TicketAuditLog.objects.create(
        ticket=ticket,
        actor=actor,
        action=TicketAuditLog.Action.REFERRED,
        from_queue=old_queue,
        to_queue=queue,
        to_user=ticket.current_assignee_user,
        description=(
            "ارسال تیکت خصوصی به مشاور اختصاصی پس از تأیید ناظر"
            if ticket.is_private_consultation
            else "ارجاع خودکار پس از تأیید پرسش اولیه"
        ),
    )


def auto_approve_for(user):
    return user.is_superuser or user.role in {
        UserRole.PROVINCE_TRUSTEE,
        UserRole.CONTENT_MODERATOR,
        UserRole.ADMIN,
    }


def can_close_ticket(user, ticket):
    return (
        ticket.status != TicketStatus.CLOSED
        and (user.is_superuser or user.role in {
            UserRole.ADMIN, UserRole.CONSULTANT, UserRole.PROVINCE_TRUSTEE,
        })
        and can_access_ticket(user, ticket)
    )


@transaction.atomic
def close_ticket(ticket, actor):
    ticket.status = TicketStatus.CLOSED
    ticket.closed_at = timezone.now()
    ticket.save(update_fields=["status", "closed_at", "updated_at"])
    TicketAuditLog.objects.create(
        ticket=ticket, actor=actor, action=TicketAuditLog.Action.CLOSED,
    )


@transaction.atomic
def close_inactive_tickets(queryset=None):
    now = timezone.now()
    cutoff = now - timedelta(days=3)
    recent = TicketMessage.objects.filter(ticket_id=OuterRef("pk"), created_at__gte=cutoff)
    if queryset is None:
        queryset = Ticket.objects.all()
    stale = queryset.filter(created_at__lt=cutoff).exclude(status=TicketStatus.CLOSED).filter(~Exists(recent))
    # A reply can commit while we wait for its ticket lock. Recheck after locking.
    locked = list(stale.order_by("pk").select_for_update().values_list("pk", flat=True))
    if not locked:
        return 0
    ids = list(stale.filter(pk__in=locked).values_list("pk", flat=True))
    Ticket.objects.filter(pk__in=ids).update(status=TicketStatus.CLOSED, closed_at=now, updated_at=now)
    TicketAuditLog.objects.bulk_create([
        TicketAuditLog(ticket_id=pk, action=TicketAuditLog.Action.CLOSED,
                       description="بسته‌شدن خودکار پس از سه روز بدون پیام")
        for pk in ids
    ])
    return len(ids)
