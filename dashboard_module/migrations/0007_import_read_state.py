from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.backends.db import SessionStore
from django.db import migrations
from django.utils import timezone
from django.utils.dateparse import parse_datetime


def import_state(apps, schema_editor):
    Session = apps.get_model("sessions", "Session")
    User = apps.get_model(settings.AUTH_USER_MODEL)
    Read = apps.get_model("dashboard_module", "NotificationRead")
    now = timezone.now()
    # Freeze the previous seven-day window once; new unread messages never age out.
    floor = now - timedelta(days=7)
    cutoffs = {}
    events = defaultdict(set)
    store = SessionStore()
    for row in Session.objects.filter(expire_date__gt=now).iterator():
        session = store.decode(row.session_data)
        uid = session.get("_auth_user_id")
        if not uid:
            continue
        raw = session.get("fanous_content_seen_at")
        if raw:
            value = parse_datetime(raw)
            if value and timezone.is_aware(value):
                cutoffs[uid] = max(cutoffs.get(uid, floor), min(value, now))
        events[uid].update(session.get("fanous_seen_events", []))
    batch = []
    for pk in User.objects.values_list("pk", flat=True).iterator():
        cutoff = cutoffs.get(str(pk), floor)
        batch.append(Read(user_id=pk, key="legacy:" + cutoff.isoformat()))
        batch.extend(Read(user_id=pk, key=k) for k in events.get(str(pk), ()))
        if len(batch) >= 1000:
            Read.objects.bulk_create(batch, ignore_conflicts=True)
            batch.clear()
    Read.objects.bulk_create(batch, ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [("dashboard_module", "0006_notificationread"), ("sessions", "0001_initial")]
    operations = [migrations.RunPython(import_state, migrations.RunPython.noop)]
