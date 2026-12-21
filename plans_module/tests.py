import json
from datetime import timedelta

import jdatetime

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from auth_module.models import Consultant, Student, User, UserRole
from counseling_module.models import StudentConsultantAssignment
from users_module.models import Access, FieldOfStudy, Grade, Province, School, Subject

from .models import ActivityType, PlanCompletion, PlanEntry, PlanSource
from .services import current_week_start, visible_students_for


class PlansModuleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        province = Province.objects.create(name="hormozgan")
        school = School.objects.create(name="مدرسه برنامه", province=province)
        grade = Grade.objects.create(title="دهم", school=school)
        cls.math_field = FieldOfStudy.objects.create(title="ریاضی", grade=grade)
        cls.humanities_field = FieldOfStudy.objects.create(title="انسانی", grade=grade)
        cls.math = Subject.objects.create(title="حسابان", field=cls.math_field)
        cls.physics = Subject.objects.create(title="فیزیک", field=cls.math_field)
        cls.literature = Subject.objects.create(title="علوم و فنون", field=cls.humanities_field)

        cls.student_user = User.objects.create_user(
            username="plan-student", password="pass12345", role=UserRole.STUDENT
        )
        cls.student = Student.objects.create(user=cls.student_user, field=cls.math_field)
        cls.second_student_user = User.objects.create_user(
            username="second-student", password="pass12345", role=UserRole.STUDENT
        )
        cls.second_student = Student.objects.create(user=cls.second_student_user, field=cls.math_field)
        cls.other_student_user = User.objects.create_user(
            username="humanities-student", password="pass12345", role=UserRole.STUDENT
        )
        cls.other_student = Student.objects.create(user=cls.other_student_user, field=cls.humanities_field)

        cls.consultant_user = User.objects.create_user(
            username="plan-consultant", password="pass12345", role=UserRole.CONSULTANT
        )
        consultant = Consultant.objects.create(consultant=cls.consultant_user)
        access = Access.objects.create(name="ticket", subject=cls.math)
        consultant.accesses.add(access)

        cls.admin_user = User.objects.create_user(
            username="plan-admin", password="pass12345", role=UserRole.ADMIN
        )
        grade.authorized_users.add(cls.admin_user, cls.consultant_user)
        StudentConsultantAssignment.objects.create(
            student=cls.student, consultant=cls.consultant_user, assigned_by=cls.admin_user
        )
        StudentConsultantAssignment.objects.create(
            student=cls.second_student, consultant=cls.consultant_user, assigned_by=cls.admin_user
        )

    def plan_payload(self, **overrides):
        scheduled_date = current_week_start()
        payload = {
            "activity_type": ActivityType.SUBJECT,
            "subject": self.math.pk,
            "title": "",
            "scheduled_date": jdatetime.date.fromgregorian(date=scheduled_date).strftime("%Y/%m/%d"),
            "start_minute": "08:00",
            "end_minute": "10:00",
            "color": "blue",
            "notes": "حل ۲۰ تست",
        }
        payload.update(overrides)
        return payload

    def test_student_can_create_plan_only_with_own_field_subject(self):
        self.client.force_login(self.student_user)
        response = self.client.post(reverse("plans_module:board"), self.plan_payload())
        self.assertEqual(response.status_code, 302)
        self.assertIn(f"week={current_week_start().isoformat()}", response.url)
        entry = PlanEntry.objects.get()
        self.assertEqual(entry.student, self.student)
        self.assertEqual(entry.subject, self.math)
        self.assertEqual(entry.source, PlanSource.SELF)

        response = self.client.post(
            reverse("plans_module:board"),
            self.plan_payload(subject=self.literature.pk, start_minute="10:00", end_minute="11:00"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(PlanEntry.objects.count(), 1)

    def test_overlapping_entries_are_rejected(self):
        PlanEntry.objects.create(
            student=self.student,
            subject=self.math,
            activity_type=ActivityType.SUBJECT,
            scheduled_date=current_week_start(),
            weekday=0,
            start_minute=9 * 60 + 15,
            end_minute=11 * 60 + 15,
            assigned_by=self.student_user,
        )
        overlapping = PlanEntry(
            student=self.student,
            subject=self.physics,
            activity_type=ActivityType.SUBJECT,
            scheduled_date=current_week_start(),
            weekday=0,
            start_minute=11 * 60 + 14,
            end_minute=12 * 60,
            assigned_by=self.student_user,
        )
        with self.assertRaises(ValidationError):
            overlapping.full_clean()
        overlapping.start_minute += 1
        overlapping.full_clean()

    def test_friday_and_minute_ranges_are_saved_shown_and_editable(self):
        self.client.force_login(self.student_user)
        friday = current_week_start() + timedelta(days=6)
        friday_jalali = jdatetime.date.fromgregorian(date=friday).strftime("%Y/%m/%d")
        payload = self.plan_payload(
            scheduled_date=friday_jalali, start_minute="۰۶:۲۵", end_minute="۰۷:۱۰",
            schedule_rows=json.dumps([{"date": friday_jalali, "start": "23:35", "end": "24:00"}]),
        )
        response = self.client.post(reverse("plans_module:board"), payload, follow=True)
        entries = PlanEntry.objects.filter(scheduled_date=friday, weekday=PlanEntry.Weekday.FRIDAY)
        self.assertEqual(list(entries.values_list("start_minute", "end_minute")), [(385, 430), (1415, 1440)])
        self.assertEqual(response.context["board_days"][-1]["entries"], list(entries))
        self.assertContains(response, "23:35 – 24:00")
        self.assertEqual(response.context["total_hours"], "۰۱:۱۰")
        entry = entries.first()
        url = reverse("plans_module:edit", args=[entry.pk])
        self.assertContains(self.client.get(url), 'value="06:25"')
        for invalid in ("24:00", "06:60", "07:10"):
            result = self.client.post(url, self.plan_payload(
                scheduled_date=friday_jalali, start_minute=invalid, end_minute="07:10",
            ))
            self.assertTrue(result.context["form"].errors)
        result = self.client.post(url, self.plan_payload(
            scheduled_date=friday_jalali, start_minute="00:00", end_minute="00:05",
        ))
        self.assertEqual(result.status_code, 302)
        entry.refresh_from_db()
        self.assertEqual((entry.start_minute, entry.end_minute), (0, 5))

    def test_consultant_sees_only_assigned_students_for_plan_assignment(self):
        visible = visible_students_for(self.consultant_user)
        self.assertIn(self.student, visible)
        self.assertIn(self.second_student, visible)
        self.assertNotIn(self.other_student, visible)

    def test_consultant_cannot_assign_subject_from_another_students_field(self):
        self.client.force_login(self.consultant_user)
        response = self.client.post(
            reverse("plans_module:board"),
            self.plan_payload(target_students=[self.other_student.pk]),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(PlanEntry.objects.exists())

    def test_consultant_can_assign_one_plan_to_multiple_students(self):
        self.client.force_login(self.consultant_user)
        board = self.client.get(reverse("plans_module:board"))
        self.assertContains(board, 'name="target_students"', count=2)
        payload = self.plan_payload(
            target_students=[self.student.pk, self.second_student.pk], color="violet"
        )
        response = self.client.post(reverse("plans_module:board"), payload)
        self.assertEqual(response.status_code, 302, response.context["form"].errors if response.context else "")
        entries = PlanEntry.objects.order_by("student_id")
        self.assertEqual(entries.count(), 2)
        self.assertEqual(len(set(entries.values_list("batch_id", flat=True))), 1)
        self.assertTrue(all(entry.source == PlanSource.CONSULTANT for entry in entries))

    def test_multiple_times_survive_invalid_row_and_save_together(self):
        self.client.force_login(self.consultant_user)
        url = reverse("plans_module:board")
        payload = self.plan_payload(target_students=[self.student.pk, self.second_student.pk])
        rows = [{"date": payload["scheduled_date"], "start": f"{hour}:00", "end": f"{hour}:30"}
                for hour in range(10, 18)]
        rows[4]["end"] = "14:00"
        response = self.client.post(url, {**payload, "schedule_rows": json.dumps(rows)})
        self.assertEqual(json.loads(response.context["form"]["schedule_rows"].value()), rows)
        self.assertFalse(PlanEntry.objects.exists())
        rows[4]["end"] = "14:30"
        response = self.client.post(url, {**payload, "schedule_rows": json.dumps(rows)})
        self.assertEqual(response.status_code, 302)
        for student in (self.student, self.second_student):
            self.assertEqual(PlanEntry.objects.filter(student=student).count(), 9)

    def test_selection_snapshot_keeps_selected_student_when_checkbox_post_is_missing(self):
        self.client.force_login(self.consultant_user)
        payload = self.plan_payload(selection_snapshot=str(self.second_student.pk))
        response = self.client.post(reverse("plans_module:board"), payload)
        self.assertEqual(response.status_code, 302, response.context["form"].errors if response.context else "")
        entry = PlanEntry.objects.get()
        self.assertEqual(entry.student, self.second_student)

    def test_admin_can_assign_non_subject_activity_to_all_students(self):
        self.client.force_login(self.admin_user)
        response = self.client.post(
            reverse("plans_module:board"),
            self.plan_payload(
                activity_type=ActivityType.LEARNING,
                subject="",
                title="جلسه مهارت مطالعه",
                apply_to_all="on",
            ),
        )
        self.assertEqual(response.status_code, 302, response.context["form"].errors if response.context else "")
        self.assertEqual(PlanEntry.objects.count(), 3)
        self.assertEqual(PlanEntry.objects.filter(source=PlanSource.ADMIN).count(), 3)

    def test_student_can_toggle_weekly_completion(self):
        entry = PlanEntry.objects.create(
            student=self.student,
            subject=self.math,
            activity_type=ActivityType.SUBJECT,
            scheduled_date=current_week_start(),
            weekday=0,
            start_minute=8 * 60,
            end_minute=9 * 60,
            assigned_by=self.consultant_user,
            source=PlanSource.CONSULTANT,
        )
        self.client.force_login(self.student_user)
        url = reverse("plans_module:toggle_completion", args=[entry.pk])
        self.client.post(url)
        session = self.student_user.study_sessions.get()
        self.assertEqual(session.duration_minutes, 60)
        self.assertEqual(session.studied_on, entry.scheduled_date)
        self.assertTrue(session.description)
        self.assertNotIn(session.subject, session.description)
        session.description = session.subject
        self.assertEqual(session.display_description, "")
        session.description = f"انجام برنامهٔ {session.subject} از 08:00 تا 09:00"
        self.assertEqual(session.display_description, "از 08:00 تا 09:00")
        self.assertEqual(session.completion.entry, entry)
        self.assertTrue(
            PlanCompletion.objects.filter(entry=entry, week_start=current_week_start()).exists()
        )
        self.client.post(url)
        self.assertFalse(PlanCompletion.objects.filter(entry=entry).exists())
        self.assertFalse(self.student_user.study_sessions.exists())

    def test_student_cannot_edit_consultant_entry(self):
        entry = PlanEntry.objects.create(
            student=self.student,
            subject=self.math,
            activity_type=ActivityType.SUBJECT,
            scheduled_date=current_week_start() + timedelta(days=1),
            weekday=1,
            start_minute=8 * 60,
            end_minute=9 * 60,
            assigned_by=self.consultant_user,
            source=PlanSource.CONSULTANT,
        )
        self.client.force_login(self.student_user)
        self.assertEqual(
            self.client.get(reverse("plans_module:edit", args=[entry.pk])).status_code, 403
        )

    def test_quick_add_opens_friday_for_selected_student_and_saves_there(self):
        self.client.force_login(self.consultant_user)
        board_url = reverse("plans_module:board")
        week = current_week_start() + timedelta(days=7)
        friday = week + timedelta(days=6)
        params = {"week": week.isoformat(), "student": self.second_student.pk}
        board = self.client.get(board_url, params)
        self.assertContains(board, 'class="weekly-day-add"', count=7)
        self.assertContains(board, f"&amp;add={friday.isoformat()}#weekly-plan-title")

        quick_url = f"{board_url}?week={week.isoformat()}&student={self.second_student.pk}&add={friday.isoformat()}"
        quick = self.client.get(quick_url)
        self.assertContains(quick, "افزودن برنامه جمعه")
        self.assertContains(quick, 'aria-hidden="false" data-has-form-errors="false"')
        form = quick.context["form"]
        self.assertEqual(form["activity_type"].value(), ActivityType.SUBJECT)
        self.assertEqual(form["target_students"].value(), [self.second_student.pk])
        saved = self.client.post(quick_url, self.plan_payload(
            scheduled_date=form["scheduled_date"].value(),
            activity_type=form["activity_type"].value(),
            target_students=form["target_students"].value(),
        ), follow=True)
        entry = PlanEntry.objects.get()
        self.assertEqual(entry.student, self.second_student)
        self.assertEqual(entry.scheduled_date, friday)
        self.assertEqual(saved.context["board_days"][-1]["entries"], [entry])
        self.assertIsNone(saved.context["quick_add_day"])
        unrelated_day = self.client.get(board_url, {**params, "add": (week - timedelta(days=1)).isoformat()})
        self.assertIsNone(unrelated_day.context["quick_add_day"])

    def test_board_groups_activities_by_day_in_time_order(self):
        week = current_week_start() - timedelta(days=7)
        later = PlanEntry.objects.create(
            student=self.student,
            subject=self.math,
            activity_type=ActivityType.SUBJECT,
            scheduled_date=week,
            weekday=0,
            start_minute=8 * 60,
            end_minute=9 * 60,
            assigned_by=self.student_user,
        )
        earlier = PlanEntry.objects.create(
            student=self.student,
            activity_type=ActivityType.REST,
            title="استراحت صبح",
            scheduled_date=week,
            weekday=0,
            start_minute=7 * 60 + 30,
            end_minute=8 * 60,
            assigned_by=self.student_user,
        )
        PlanCompletion.objects.create(entry=earlier, week_start=week)
        self.client.force_login(self.student_user)
        response = self.client.get(reverse("plans_module:board"), {"week": week.isoformat()})
        self.assertEqual(len(response.context["board_days"]), 7)
        self.assertEqual(response.context["board_days"][0]["entries"], [earlier, later])
        self.assertContains(response, "weekly-plan-day")
        self.assertContains(response, "07:30 – 08:00")
        self.assertContains(response, 'aria-pressed="true"')
        self.assertContains(response, reverse("plans_module:edit", args=[earlier.pk]))
        rows = response.context["timetable"]
        self.assertEqual([row["start"] for row in rows], ["07:30", "08:00"])
        self.assertEqual(rows[0]["cells"][0]["entries"], [earlier])
        self.assertEqual(rows[1]["cells"][0]["entries"], [later])
        self.assertContains(response, 'scope="row"', count=2)
        slot = self.client.get(reverse("plans_module:board"), {
            "week": week.isoformat(), "add": (week + timedelta(days=1)).isoformat(), "start": "07:30",
        })
        self.assertEqual(slot.context["form"]["start_minute"].value(), "07:30")
        self.assertEqual(slot.context["form"]["end_minute"].value(), "08:30")
        self.assertContains(response, "هفته جاری")
        self.assertRedirects(
            self.client.post(reverse("plans_module:delete", args=[earlier.pk])),
            f"{reverse('plans_module:board')}?week={week.isoformat()}#weekly-plan-title",
        )
