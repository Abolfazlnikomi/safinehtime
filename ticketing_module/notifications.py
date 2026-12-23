from django.db.models import Q
from django.db.models.functions import Coalesce
from django.urls import reverse

from auth_module.models import UserRole
from .models import ModerationStatus, TicketMessage, TicketQueue
from .services import can_access_ticket


def ticket_notifications(user, since, now, limit=6):
    """Newest incoming message per ticket, dated when visible to the recipient."""
    from dashboard_module.models import NotificationRead
    messages = NotificationRead.unread(TicketMessage.objects.filter(is_internal=False).exclude(sender=user), user, "ticket:")
    if user.is_superuser or user.role == UserRole.ADMIN:
        messages = messages.exclude(moderation_status=ModerationStatus.REJECTED)
    elif user.role == UserRole.CONTENT_MODERATOR:
        messages = messages.filter(moderation_status=ModerationStatus.PENDING)
    else:
        messages = messages.filter(moderation_status=ModerationStatus.APPROVED)
        if user.role == UserRole.STUDENT:
            messages = messages.filter(ticket__student__user=user)
        elif user.role in (UserRole.CONSULTANT, UserRole.PROVINCE_TRUSTEE):
            queue = TicketQueue.CONSULTANT if user.role == UserRole.CONSULTANT else TicketQueue.TRUSTEE
            messages = messages.filter(ticket__current_queue=queue).filter(
                Q(ticket__current_assignee_user__isnull=True) | Q(ticket__current_assignee_user=user)
            )
        else:
            return []
    if user.is_superuser or user.role in (UserRole.ADMIN, UserRole.CONTENT_MODERATOR):
        messages = messages.filter(created_at__gt=since, created_at__lte=now).order_by("-created_at", "-pk")
    else:
        messages = messages.annotate(visible_at=Coalesce("reviewed_at", "created_at")).filter(
            visible_at__gt=since, visible_at__lte=now
        ).order_by("-visible_at", "-pk")
    items = []
    seen = set()
    for message in messages.select_related("ticket__student__user", "ticket__subject",
                                           "ticket__student__field__grade__school__province").iterator(chunk_size=32):
        if message.ticket_id in seen or not can_access_ticket(user, message.ticket):
            continue
        seen.add(message.ticket_id)
        items.append({
            "kind": "ticket",
            "key": f"ticket:{message.pk}",
            "student_id": message.ticket.student_id if message.sender_id == message.ticket.student.user_id else None,
            "title": f"پیام تازه در تیکت شمارهٔ {message.ticket_id}",
            "description": "مشاهده تیکت",
            "url": reverse("ticketing:detail", args=[message.ticket_id]),
            "published_at": getattr(message, "visible_at", message.created_at),
        })
        if limit and len(items) >= limit:
            break
    return items
