from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class StudySession(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="study_sessions"
    )
    subject = models.CharField(max_length=80)
    description = models.TextField(max_length=1000, default="")
    completion = models.OneToOneField(
        "plans_module.PlanCompletion", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="study_session",
    )
    studied_on = models.DateField(default=timezone.localdate)
    duration_minutes = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(1440)]
    )

    @property
    def display_description(self):
        text = self.description.strip()
        if self.completion_id:
            if text == self.subject.strip():
                return ""
            # Older plan completions included the subject in the generated time label.
            prefix = f"انجام برنامهٔ {self.subject} از "
            if text.startswith(prefix):
                return "از " + text[len(prefix):]
        return text

    class Meta:
        ordering = ["-studied_on", "-pk"]
        indexes = [models.Index(fields=["student", "-studied_on", "-id"], name="study_student_date_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(duration_minutes__gte=1, duration_minutes__lte=1440),
                name="study_valid_duration",
            ),
        ]
