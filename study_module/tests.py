from datetime import timedelta
from io import BytesIO
from openpyxl import load_workbook
from openpyxl.chart import BarChart, PieChart

import jdatetime
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from auth_module.models import Student, UserRole
from users_module.models import FieldOfStudy, Grade, Province, School

from .models import StudySession


class StudySessionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.student = users.create_user(username="study-student", role=UserRole.STUDENT)
        cls.other = users.create_user(username="other-study-student", role=UserRole.STUDENT)
        cls.consultant = users.create_user(username="study-consultant", role=UserRole.CONSULTANT)

    def setUp(self):
        self.client.force_login(self.student)
        self.index_url = reverse("study_module:index")
        self.today = timezone.localdate()

    def payload(self, **extra):
        return {
            "subject": "ریاضی",
            "description": "حل تمرین فصل اول",
            "studied_on": jdatetime.date.fromgregorian(date=self.today).strftime("%Y/%m/%d"),
            "hours": "۱",
            "minutes": "۲۵",
            **extra,
        }

    def save_session(self, subject, minutes, **fields):
        return StudySession.objects.create(
            student=fields.pop("student", self.student),
            subject=subject,
            duration_minutes=minutes,
            studied_on=fields.pop("studied_on", self.today),
        )

    def test_description_is_required(self):
        response = self.client.post(self.index_url, self.payload(description="  "))
        self.assertIn("description", response.context["form"].errors)
        self.assertFalse(StudySession.objects.exists())

    def test_filtered_ranking_and_day_ticket(self):
        from counseling_module.models import StudentConsultantAssignment
        from ticketing_module.models import Ticket
        users = get_user_model().objects
        admin = users.create_user(username="report-admin", role=UserRole.ADMIN)
        school = School.objects.create(name="الف", province=Province.objects.create(name="kerman"))
        grade = Grade.objects.create(title="دهم", school=school)
        field = FieldOfStudy.objects.create(title="ریاضی", grade=grade)
        profile = Student.objects.create(user=self.student, field=field)
        Student.objects.create(user=self.other, field=field)
        Student.objects.create(user=users.create_user(username="zero", role=UserRole.STUDENT), field=field)
        self.save_session("ریاضی", 120)
        self.save_session("علوم", 60, student=self.other)
        self.client.force_login(admin)
        url = reverse("study_module:reports")
        response = self.client.get(url, {"school": school.pk, "grade": grade.pk, "field": field.pk})
        self.assertEqual([(s.total_minutes, s.level) for s in response.context["students"]],
                         [(120, "high"), (60, "mid"), (0, "low")])
        self.assertEqual(len(self.client.get(url, {"field": "invalid"}).context["students"]), 0)
        self.client.force_login(self.consultant)
        post_url = reverse("study_module:day_ticket", args=[profile.pk])
        data = {"date": self.payload()["studied_on"], "content": "تمرین بیشتر"}
        self.assertEqual(self.client.post(post_url, data).status_code, 404)
        StudentConsultantAssignment.objects.create(student=profile, consultant=self.consultant)
        response = self.client.post(post_url, data)
        ticket = Ticket.objects.get()
        self.assertRedirects(response, reverse("ticketing:detail", args=[ticket.pk]))
        self.assertEqual(ticket.study_date, self.today)
        edit = reverse("ticketing:edit_message", args=[ticket.messages.get().pk])
        self.assertEqual(self.client.post(edit, {"content": "تمرین دوم"}).status_code, 302)
        self.client.force_login(self.student)
        self.assertContains(self.client.get(reverse("ticketing:list")), ticket.title)
        self.assertEqual(self.client.post(edit, data).status_code, 403)
        self.assertEqual(ticket.messages.get().content, "تمرین دوم")

    def test_create_session_and_display_both_charts(self):
        self.assertRedirects(
            self.client.post(self.index_url, self.payload(subject="  رياضی   پایه ")),
            self.index_url,
        )
        session = StudySession.objects.get(student=self.student)
        self.assertEqual(session.subject, "ریاضی پایه")
        self.assertEqual(session.duration_minutes, 85)
        self.assertEqual(session.studied_on, self.today)
        self.save_session("ریاضی پایه", 35)
        self.save_session("شیمی", 40)
        for url in (self.index_url, reverse("dashboard")):
            with self.subTest(url=url):
                response = self.client.get(url)
                summary = response.context["study_summary"]
                self.assertEqual(summary["total"], "۲ ساعت و ۴۰ دقیقه")
                self.assertEqual(summary["subject_count"], "۲")
                self.assertEqual(summary["session_count"], "۳")
                self.assertEqual([row["share"] for row in summary["rows"]], ["۷۵", "۲۵"])
                self.assertEqual({row["color"] for row in summary["rows"]}, {"#7c3aed", "#f43f5e"})
                self.assertIn("#7c3aed 0.000000% 75.000000%, #f43f5e 75.000000% 100.000000%", summary["segments"])
                self.assertContains(response, "study-bar-track")
                self.assertContains(response, "study-donut")
                self.assertContains(response, "study_module/study.css")

    def test_invalid_duration_and_future_date_are_not_saved(self):
        tomorrow = jdatetime.date.fromgregorian(date=self.today + timedelta(days=1)).strftime("%Y/%m/%d")
        for values in (
            {"hours": "", "minutes": ""},
            {"hours": "0", "minutes": "-1"},
            {"minutes": "۶۰"},
            {"hours": "24", "minutes": "1"},
            {"studied_on": tomorrow},
            {"studied_on": "123"},
        ):
            with self.subTest(values=values):
                response = self.client.post(self.index_url, self.payload(**values))
                self.assertTrue(response.context["form"].errors)
        self.assertFalse(StudySession.objects.exists())

    def test_period_limits_and_history_are_private(self):
        self.save_session("لبه بازه", 70, studied_on=self.today - timedelta(days=6))
        self.save_session("ادبیات", 30, studied_on=self.today - timedelta(days=7))
        self.save_session("جغرافیا", 20, studied_on=self.today - timedelta(days=40))
        self.save_session("درس خصوصی", 60, student=self.other)
        for period, total in (
            ("bad", "۱ ساعت و ۱۰ دقیقه"), ("7", "۱ ساعت و ۱۰ دقیقه"),
            ("30", "۱ ساعت و ۴۰ دقیقه"), ("all", "۲ ساعت"),
        ):
            with self.subTest(period=period):
                response = self.client.get(self.index_url, {"period": period})
                self.assertEqual(response.context["study_summary"]["total"], total)
                self.assertEqual(response.context["history"].paginator.count, 3)
                self.assertNotContains(response, "درس خصوصی")
        dashboard = self.client.get(reverse("dashboard"))
        self.assertNotContains(dashboard, "درس خصوصی")
        self.assertContains(dashboard, 'id="dashboard-study"')

    def test_edit_and_confirm_delete_own_session(self):
        session = self.save_session("ریاضی", 85)
        edit_url = reverse("study_module:edit", args=[session.pk])
        delete_url = reverse("study_module:delete", args=[session.pk])
        self.assertEqual(self.client.get(edit_url).context["form"].initial["minutes"], 25)
        self.assertRedirects(self.client.post(edit_url, self.payload(subject="شیمی")), self.index_url)
        session.refresh_from_db()
        self.assertEqual(session.subject, "شیمی")
        self.assertContains(self.client.get(delete_url), "این جلسه برای همیشه حذف می‌شود")
        self.assertTrue(StudySession.objects.filter(pk=session.pk).exists())
        self.assertRedirects(self.client.post(delete_url), self.index_url)
        self.assertFalse(StudySession.objects.filter(pk=session.pk).exists())

    def test_cannot_edit_or_delete_another_students_session(self):
        session = self.save_session("ریاضی", 85, student=self.other)
        for action in ("edit", "delete"):
            url = reverse(f"study_module:{action}", args=[session.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.post(url, self.payload()).status_code, 404)
        self.assertTrue(StudySession.objects.filter(pk=session.pk).exists())

    def test_requires_student_account(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.index_url).status_code, 302)
        self.client.force_login(self.consultant)
        self.assertEqual(self.client.get(self.index_url).status_code, 403)
        self.assertEqual(self.client.post(self.index_url, self.payload()).status_code, 403)

    def test_personal_report_and_export_are_bound_to_login(self):
        self.save_session("ریاضی", 20)
        self.save_session("درس محرمانه", 45, student=self.other)
        url = reverse("study_module:my_report")
        params = {"date": self.payload()["studied_on"], "student_id": self.other.pk}
        response = self.client.get(url, params)
        self.assertEqual(response.context["history"].paginator.count, 1)
        self.assertContains(response, "ریاضی")
        self.assertNotContains(response, "درس محرمانه")
        export = self.client.get(url, {**params, "export": "xlsx"})
        self.assertNotContains(response, "export=xlsx")
        self.assertNotIn("Content-Disposition", export)
        self.assertNotContains(export, "درس محرمانه")
        self.assertEqual(self.client.get(reverse("study_module:reports")).status_code, 403)

    def test_staff_daily_report_filters_summary_history_and_export(self):
        admin = get_user_model().objects.create_user(username="study-admin", role=UserRole.ADMIN)
        province = Province.objects.create(name="hormozgan")
        school = School.objects.create(name="مدرسه مطالعه", province=province)
        grade = Grade.objects.create(title="دهم", school=school)
        field = FieldOfStudy.objects.create(title="ریاضی", grade=grade)
        profile = Student.objects.create(user=self.student, field=field)
        url = reverse("study_module:report_detail", args=[profile.pk])
        selected_date = self.today - timedelta(days=35)
        for index in range(26):
            self.save_session("فیزیک", 5, studied_on=selected_date)
        self.save_session("تاریخ", 30)
        self.save_session("درس خصوصی", 60, student=self.other, studied_on=selected_date)
        date_value = jdatetime.date.fromgregorian(date=selected_date).strftime("%Y/%m/%d")
        self.client.force_login(admin)
        recent_days = self.client.get(url).context["registered_days"]
        self.assertEqual([day["studied_on"] for day in recent_days], [self.today])
        all_days = self.client.get(url, {"period": "all"})
        self.assertContains(all_days, "روزهای ثبت‌شده")
        self.assertContains(all_days, 'type="hidden" name="date"', count=1)
        self.assertContains(all_days, 'class="study-day-ticket"', count=2)
        self.assertNotContains(all_days, "jalalidatepicker")
        days = all_days.context["registered_days"]
        self.assertEqual([day["studied_on"] for day in days], [self.today, selected_date])
        self.assertEqual(days[1]["session_count"], 26)
        self.assertEqual(days[1]["duration"], "۲ ساعت و ۱۰ دقیقه")
        self.assertContains(all_days, "#study-sessions", count=3)
        response = self.client.get(url, {"date": date_value})
        self.assertEqual(response.context["selected_date"], selected_date)
        self.assertEqual(response.context["study_summary"]["total"], "۲ ساعت و ۱۰ دقیقه")
        self.assertEqual(response.context["study_summary"]["session_count"], "۲۶")
        self.assertEqual(response.context["history"].paginator.count, 26)
        self.assertNotContains(response, "درس خصوصی")
        self.assertContains(response, "جلسه‌های روز انتخابی")
        self.assertContains(response, "&amp;date=")
        clicked = self.client.get(url, {"period": "all", "date": days[1]["date_label"]})
        self.assertContains(clicked, 'aria-current="date"')
        self.assertContains(clicked, "نمایش کل بازه")
        self.assertNotContains(clicked, "<strong>تاریخ</strong>", html=True)
        second_page = self.client.get(url, {"date": date_value, "page": 2})
        self.assertEqual(len(second_page.context["history"].object_list), 1)
        export = self.client.get(url, {"date": date_value, "export": "xlsx"})
        workbook = load_workbook(BytesIO(export.content))
        summary, details = workbook.worksheets
        self.assertEqual(summary["B2"].value, 130)
        self.assertEqual(summary["E2"].value, 26)
        self.assertEqual([type(chart) for chart in summary._charts], [PieChart, BarChart])
        self.assertEqual(summary._charts[1].type, "col")
        self.assertEqual(details.max_row, 28)
        self.assertEqual({row[1] for row in list(details.values)[1:-1]}, {"فیزیک"})
        empty_date = jdatetime.date.fromgregorian(date=selected_date - timedelta(days=1)).strftime("%Y/%m/%d")
        self.assertContains(self.client.get(url, {"date": empty_date}), "در این تاریخ جلسه‌ای ثبت نشده است.")
        invalid = self.client.get(url, {"date": "invalid", "export": "xlsx"})
        self.assertTrue(invalid.context["date_form"].errors)
        self.client.force_login(self.consultant)
        self.assertEqual(self.client.get(url, {"date": date_value}).status_code, 404)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertNotContains(dashboard, 'id="dashboard-study"')
        self.assertNotContains(dashboard, f'href="{self.index_url}"')
