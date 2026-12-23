from functools import reduce
from operator import or_

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.utils import timezone

from ticketing_module.attachments import VIDEO_EXTENSIONS, VIDEO_LIFETIME
from ticketing_module.models import TicketMessage


class Command(BaseCommand):
    help = "Delete ticket video files seven days after upload without deleting the message."

    def handle(self, *args, **options):
        video_names = reduce(or_, (Q(attachment__iendswith=extension) for extension in sorted(VIDEO_EXTENSIONS)))
        messages = TicketMessage.objects.filter(video_names, created_at__lte=timezone.now() - VIDEO_LIFETIME).order_by("pk")
        removed = 0
        for item in messages.iterator(chunk_size=200):
            name = item.attachment.name
            item.attachment.storage.delete(name)
            removed += TicketMessage.objects.filter(pk=item.pk, attachment=name).update(attachment="", video_removed=True)
        self.stdout.write(f"Removed {removed} expired ticket videos.")
