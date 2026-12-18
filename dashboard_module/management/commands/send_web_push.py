import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from dashboard_module.push import dispatch_once

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Send pending browser push notifications; use --watch for continuous delivery."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true")

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            try:
                dispatch_once()
            except Exception:
                if not options["watch"]:
                    raise
                logger.exception("Push scan failed")
            if not options["watch"]:
                return
            time.sleep(30)
