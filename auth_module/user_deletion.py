import hashlib
import json
from collections import defaultdict

from django.db.models.deletion import Collector


HISTORY_LABELS = {
    "admin.LogEntry": "رویدادهای پنل مدیریت",
    "assignments_module.Assignment": "تکالیف ثبت‌شده",
    "assignments_module.Submission": "پاسخ‌ها و نمره‌های تکالیف",
    "assignments_module.Review": "بررسی‌های تکالیف",
    "auth_module.Student": "پروفایل‌های دانش‌آموزی",
    "auth_module.Consultant": "محدوده‌های دسترسی مشاور",
    "auth_module.ProvinceTrustee": "پروفایل‌های معتمد استان",
    "blog_module.Post": "نوشته‌های وبلاگ",
    "classroom_module.OnlineClass": "کلاس‌های آنلاین",
    "counseling_module.StudentConsultantAssignment": "ارجاع‌های دانش‌آموز به مشاور",
    "courses_module.Course": "دوره‌های آموزشی",
    "courses_module.CourseEpisode": "جلسه‌های دوره",
    "courses_module.CourseSection": "بخش‌های دوره",
    "courses_module.CourseResource": "منابع دوره",
    "courses_module.CourseView": "بازدیدهای دوره",
    "courses_module.CourseEnrollment": "ثبت‌نام‌های دوره",
    "courses_module.CourseRating": "امتیازهای دوره",
    "dashboard_module.UserPresence": "سوابق حضور در سامانه",
    "news_module.Article": "خبرها",
    "plans_module.PlanEntry": "برنامه‌های درسی",
    "plans_module.PlanCompletion": "ثبت انجام برنامهٔ درسی",
    "questions_module.Question": "سؤال‌های بانک سؤال",
    "questions_module.Choice": "گزینه‌های بانک سؤال",
    "questions_module.PracticeSession": "جلسه‌های تمرین",
    "questions_module.PracticeAnswer": "پاسخ‌های تمرین",
    "questions_module.ExamSession": "جلسه‌های آزمون بانک سؤال",
    "questions_module.ExamAnswer": "پاسخ‌های آزمون بانک سؤال",
    "quiz_module.Quiz": "آزمون‌ها",
    "quiz_module.QuizQuestion": "سؤال‌های آزمون",
    "quiz_module.QuizChoice": "گزینه‌های آزمون",
    "quiz_module.QuizAttempt": "شرکت در آزمون‌ها",
    "quiz_module.QuizAnswer": "پاسخ‌های آزمون",
    "quiz_module.QuizEvent": "رویدادهای آزمون",
    "student_records.ReportCard": "کارنامه‌ها",
    "student_records.SubjectGrade": "نمره‌های کارنامه",
    "student_records.CounselingNote": "یادداشت‌های مشاوره",
    "study_module.StudySession": "جلسه‌های مطالعه",
    "ticketing_module.Ticket": "تیکت‌ها",
    "ticketing_module.TicketMessage": "پیام‌های تیکت",
    "ticketing_module.TicketAuditLog": "رویدادهای تیکت",
}


class UserDeletionPlan(Collector):
    include_protected_user_history = True

    def can_fast_delete(self, objs, from_field=None):
        return False

    def __init__(self, users):
        super().__init__(using=users.db, origin=users)
        self.collect(users)
        deleted_ids = {
            model: {item.pk for item in items} for model, items in self.data.items()
        }
        detached_ids = defaultdict(set)
        updates = []
        for (field, value), batches in self.field_updates.items():
            if value is not None:
                continue
            model = field.model
            ids = {item.pk for batch in batches for item in batch} - deleted_ids.get(model, set())
            if ids:
                updates.append((model._meta.label, field.name, sorted(ids)))
                detached_ids[model].update(ids)
        snapshot = [
            sorted((model._meta.label, sorted(ids)) for model, ids in deleted_ids.items()),
            sorted(updates),
        ]
        self.fingerprint = hashlib.sha256(json.dumps(snapshot).encode()).hexdigest()
        self.users = sorted(self.data.get(users.model, ()), key=lambda user: user.pk)
        self.history = self._summary(deleted_ids, users.model)
        self.detached_history = self._summary(detached_ids, users.model)
        self.deletes_assignments = any(
            model._meta.label == "assignments_module.Assignment" and ids
            for model, ids in deleted_ids.items()
        )

    @staticmethod
    def _summary(records, user_model):
        return sorted(
            (HISTORY_LABELS.get(model._meta.label, model._meta.verbose_name_plural), len(ids))
            for model, ids in records.items()
            if ids and model is not user_model and not model._meta.auto_created
        )
