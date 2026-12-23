from django.db import models
from auth_module.models import UserRole


class RoleAvailability(models.Model):
    role = models.CharField(max_length=20, choices=UserRole.choices, unique=True)
    is_active = models.BooleanField(default=True)

    @classmethod
    def enabled(cls, role):
        return role == UserRole.ADMIN or not cls.objects.filter(role=role, is_active=False).exists()


class ModuleAvailability(models.Model):
    class Code(models.TextChoices):
        QUESTION_BANK = "question_bank", "بانک سؤالات"
        COURSES = "courses", "دوره‌ها و درس‌ها"
        QUIZZES = "quizzes", "آزمون‌ها"

    code = models.CharField(max_length=30, choices=Code.choices, unique=True)
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.get_code_display()} - {'فعال' if self.is_active else 'غیرفعال'}"


class UserPresence(models.Model):
    user = models.OneToOneField("auth_module.User", on_delete=models.CASCADE, related_name="site_presence")
    last_seen = models.DateTimeField(db_index=True)


class PresencePeak(models.Model):
    day = models.DateField(unique=True)
    count = models.PositiveIntegerField(default=0)
    recorded_at = models.DateTimeField()


class PushKey(models.Model):
    private_key = models.TextField()
    public_key = models.CharField(max_length=160)


class PushSubscription(models.Model):
    user = models.ForeignKey("auth_module.User", on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=2048, unique=True)
    p256dh = models.CharField(max_length=160)
    auth = models.CharField(max_length=64)
    session_key = models.CharField(max_length=40, db_index=True)
    last_checked = models.DateTimeField()
    seen_events = models.JSONField(default=list)


class NotificationRead(models.Model):
    user = models.ForeignKey("auth_module.User", on_delete=models.CASCADE)
    key = models.CharField(max_length=200)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="unique_notification_read")]

    @classmethod
    def record(cls, user, keys):
        cls.objects.bulk_create([cls(user=user, key=k) for k in set(keys)], ignore_conflicts=True)

    @classmethod
    def unread(cls, queryset, user, prefix):
        from django.db.models.functions import Cast, Concat
        key = Concat(models.Value(prefix), Cast(models.OuterRef("pk"), models.CharField()))
        return queryset.filter(~models.Exists(cls.objects.filter(user=user, key=key)))
