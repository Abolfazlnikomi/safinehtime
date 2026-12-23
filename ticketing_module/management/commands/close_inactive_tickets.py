import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections, OperationalError

from ticketing_module.media import purge_videos
from ticketing_module.services import close_inactive_tickets


class Command(BaseCommand):
    help = "Close tickets with no new messages for more than 72 hours."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true")

    def handle(self, *args, **options):
        while True:
            if options["watch"]:
                close_old_connections()
            try:
                purge_videos()
                count = close_inactive_tickets()
                if count or not options["watch"]:
                    self.stdout.write(f"Closed {count} inactive tickets.")
            except OperationalError as exc:
                if not options["watch"]:
                    raise
                self.stderr.write(str(exc))
            if not options["watch"]:
                return
            time.sleep(60)
