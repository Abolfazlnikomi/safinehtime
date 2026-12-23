from django.test import TestCase
from django.urls import reverse

from auth_module.models import ProvinceTrustee, Student, User, UserRole
from ticketing_module.models import ModerationStatus, Ticket, TicketQueue
from users_module.models import FieldOfStudy, Grade, Province, School
from questions_module.models import ExamSession

from .models import StudentConsultantAssignment
from .services import manageable_students_for


class CounselingFlowTests(TestCase):
    def test_bulk_assignment_and_report_permissions(self):
        from study_module.models import StudySession
        from django.utils import timezone
        from zipfile import ZipFile
        from io import BytesIO

        bulk_url = reverse("counseling:bulk_assign")
        payload = {"student_ids": [self.student.pk, self.other_student.pk], "consultant": self.consultant.pk}
        self.client.force_login(self.trustee)
        self.assertEqual(self.client.post(bulk_url, payload).status_code, 403)
        self.assertFalse(StudentConsultantAssignment.objects.exists())
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.post(bulk_url, payload).status_code, 302)
        self.assertEqual(StudentConsultantAssignment.objects.filter(consultant=self.consultant).count(), 2)
        StudySession.objects.create(student=self.student_user, subject="Math", duration_minutes=75, studied_on=timezone.localdate())
        url = reverse("study_module:report_detail", args=[self.student.pk])
        other_url = reverse("study_module:report_detail", args=[self.other_student.pk])
        directory_url = reverse("study_module:reports")
        for actor in (self.admin_user, self.trustee, self.consultant):
            self.client.force_login(actor)
            with self.subTest(role=actor.role):
                for report_url in (directory_url, url):
                    report = self.client.get(report_url)
                    self.assertContains(report, 'id="study-staff-report-theme"')
                    self.assertContains(report, 'class="study-ui study-page study-staff-report')
                    self.assertContains(report, "color-scheme: light;")
                self.assertContains(self.client.get(directory_url), f'href="{url}"')
            response = self.client.get(url, {"export": "xlsx"})
            self.assertEqual(response.status_code, 200)
            with ZipFile(BytesIO(response.content)) as workbook:
                self.assertIn(b"<v>75</v>", workbook.read("xl/worksheets/sheet1.xml"))
        self.client.force_login(self.trustee)
        self.assertEqual(self.client.get(other_url, {"export": "xlsx"}).status_code, 404)
        self.client.force_login(self.other_consultant)
        self.assertEqual(self.client.get(url, {"export": "xlsx"}).status_code, 404)

    def test_role_disable_preserves_assignments_and_blocks_sessions(self):
        from dashboard_module.models import RoleAvailability
        from ticketing_module.models import TicketType, TicketStatus, TicketAuditLog
        from ticketing_module.services import route_after_initial_approval

        StudentConsultantAssignment.objects.create(student=self.student, consultant=self.consultant)
        existing = Ticket.objects.create(student=self.student, title="Existing", ticket_type=TicketType.PSYCHOLOGY,
                                         current_queue=TicketQueue.CONSULTANT, status=TicketStatus.OPEN)
        self.client.force_login(self.admin_user)
        toggle = reverse("toggle_role", args=[UserRole.CONSULTANT])
        self.assertEqual(self.client.post(toggle).status_code, 302)
        self.assertFalse(RoleAvailability.enabled(UserRole.CONSULTANT))
        existing.refresh_from_db()
        self.assertEqual(existing.current_queue, TicketQueue.ADMIN)
        self.assertTrue(TicketAuditLog.objects.filter(ticket=existing, to_queue=TicketQueue.ADMIN).exists())
        incoming = Ticket.objects.create(student=self.student, title="Incoming", ticket_type=TicketType.PSYCHOLOGY)
        route_after_initial_approval(incoming, self.student_user)
        self.assertEqual(incoming.current_queue, TicketQueue.ADMIN)
        self.assertEqual(self.client.post(reverse("toggle_role", args=[UserRole.ADMIN])).status_code, 403)
        self.client.force_login(self.consultant)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("auth_module:login"))
        self.client.force_login(self.student_user)
        self.assertEqual(self.client.get(reverse("study_module:index")).status_code, 200)
        self.assertTrue(StudentConsultantAssignment.objects.filter(student=self.student).exists())
        self.client.force_login(self.admin_user)
        self.client.post(toggle)
        self.assertTrue(RoleAvailability.enabled(UserRole.CONSULTANT))

    @classmethod
    def setUpTestData(cls):
        cls.province = Province.objects.create(name="hormozgan")
        cls.other_province = Province.objects.create(name="kerman")
        school = School.objects.create(name="مدرسه هرمزگان", province=cls.province)
        other_school = School.objects.create(name="مدرسه کرمان", province=cls.other_province)
        grade = Grade.objects.create(title="دهم", school=school)
        other_grade = Grade.objects.create(title="دهم", school=other_school)
        field = FieldOfStudy.objects.create(title="ریاضی", grade=grade)
        other_field = FieldOfStudy.objects.create(title="تجربی", grade=other_grade)

        cls.student_user = User.objects.create_user(
            username="assigned-student", password="pass12345", role=UserRole.STUDENT,
            first_name="علی", last_name="دانش‌آموز"
        )
        cls.student = Student.objects.create(user=cls.student_user, field=field)
        cls.other_student_user = User.objects.create_user(
            username="other-province-student", password="pass12345", role=UserRole.STUDENT
        )
        cls.other_student = Student.objects.create(user=cls.other_student_user, field=other_field)
        cls.consultant = User.objects.create_user(
            username="dedicated-consultant", password="pass12345", role=UserRole.CONSULTANT,
            first_name="سارا", last_name="مشاور"
        )
        cls.other_consultant = User.objects.create_user(
            username="other-consultant", password="pass12345", role=UserRole.CONSULTANT
        )
        cls.trustee = User.objects.create_user(
            username="province-trustee", password="pass12345", role=UserRole.PROVINCE_TRUSTEE
        )
        ProvinceTrustee.objects.create(user=cls.trustee, province=cls.province)
        cls.admin_user = User.objects.create_user(
            username="system-admin", password="pass12345", role=UserRole.ADMIN
        )
        cls.moderator = User.objects.create_user(
            username="counseling-moderator",
            password="pass12345",
            role=UserRole.CONTENT_MODERATOR,
        )

    def test_trustee_only_manages_students_in_own_province(self):
        visible = manageable_students_for(self.trustee)
        self.assertIn(self.student, visible)
        self.assertNotIn(self.other_student, visible)
        self.client.force_login(self.trustee)
        response = self.client.post(
            reverse("counseling:assign", args=[self.other_student.pk]),
            {"consultant": self.consultant.pk},
        )
        self.assertEqual(response.status_code, 404)

    def test_admin_can_filter_students_by_province_and_school(self):
        self.client.force_login(self.admin_user)
        school_id = self.student.field.grade.school_id
        response = self.client.get(reverse("counseling:manage"), {
            "province": self.province.pk, "school": school_id,
        })
        self.assertEqual(response.status_code, 200)
        self.assertQuerySetEqual(response.context["students"], [self.student])
        self.assertEqual(response.context["selected_school"], school_id)

        other_response = self.client.get(reverse("counseling:manage"), {
            "province": self.other_province.pk, "school": school_id,
        })
        self.assertQuerySetEqual(other_response.context["students"], [self.other_student])
        self.assertIsNone(other_response.context["selected_school"])

    def test_admin_assigns_and_reassigns_student(self):
        self.client.force_login(self.admin_user)
        manage_page = self.client.get(reverse("counseling:manage"))
        self.assertEqual(manage_page.status_code, 200)
        self.assertContains(manage_page, "هر دانش‌آموز، یک همراه مشخص")
        self.client.post(
            reverse("counseling:assign", args=[self.student.pk]),
            {"consultant": self.consultant.pk, "note": "پیگیری هفتگی"},
        )
        assignment = StudentConsultantAssignment.objects.get(student=self.student)
        self.assertEqual(assignment.consultant, self.consultant)
        self.assertEqual(assignment.assigned_by, self.admin_user)

        self.client.post(
            reverse("counseling:assign", args=[self.student.pk]),
            {"consultant": self.other_consultant.pk},
        )
        assignment.refresh_from_db()
        self.assertEqual(assignment.consultant, self.other_consultant)
        self.assertEqual(StudentConsultantAssignment.objects.filter(student=self.student).count(), 1)

    def test_consultant_sees_assigned_student_in_my_students(self):
        StudentConsultantAssignment.objects.create(
            student=self.student, consultant=self.consultant, assigned_by=self.admin_user
        )
        self.client.force_login(self.consultant)
        response = self.client.get(reverse("counseling:my_students"))
        self.assertContains(response, "علی دانش‌آموز")
        self.client.force_login(self.other_consultant)
        self.assertNotContains(self.client.get(reverse("counseling:my_students")), "علی دانش‌آموز")

    def test_only_assigned_consultant_can_see_student_exam_performance(self):
        StudentConsultantAssignment.objects.create(
            student=self.student, consultant=self.consultant, assigned_by=self.admin_user
        )
        ExamSession.objects.create(
            user=self.student_user,
            total_questions=10,
            correct_count=8,
            wrong_count=2,
            percent=80,
            status=ExamSession.Status.DONE,
        )
        url = reverse("counseling:student_performance", args=[self.student.pk])

        self.client.force_login(self.consultant)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "80.0٪")
        self.assertContains(response, "نمودار عملکرد آزمون‌ها")

        self.client.force_login(self.other_consultant)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_private_text_messages_are_sent_directly_to_assigned_consultant(self):
        StudentConsultantAssignment.objects.create(
            student=self.student, consultant=self.consultant, assigned_by=self.admin_user
        )
        self.client.force_login(self.student_user)
        consultant_page = self.client.get(reverse("counseling:my_consultant"))
        self.assertContains(consultant_page, "سارا مشاور")
        response = self.client.post(
            reverse("counseling:private_ticket"),
            {"title": "برنامه آزمون", "content": "برای آزمون بعدی چه کار کنم؟"},
        )
        ticket = Ticket.objects.get()
        self.assertRedirects(response, reverse("ticketing:detail", args=[ticket.pk]))
        self.assertTrue(ticket.is_private_consultation)
        self.assertEqual(ticket.current_queue, TicketQueue.CONSULTANT)
        self.assertEqual(ticket.status, "OPEN")
        self.assertEqual(ticket.current_assignee_user, self.consultant)
        first_message = ticket.messages.get()
        self.assertEqual(first_message.moderation_status, ModerationStatus.APPROVED)
        self.assertIsNone(first_message.reviewed_by_id)

        self.client.force_login(self.other_consultant)
        self.assertEqual(self.client.get(reverse("ticketing:detail", args=[ticket.pk])).status_code, 403)
        self.client.force_login(self.consultant)
        self.assertContains(self.client.get(reverse("ticketing:detail", args=[ticket.pk])), first_message.content)
        self.client.post(
            reverse("ticketing:add_message", args=[ticket.pk]),
            {"content": "پاسخ خصوصی مشاور"},
        )
        answer = ticket.messages.get(sender=self.consultant)
        self.assertEqual(answer.moderation_status, ModerationStatus.APPROVED)

        self.client.force_login(self.student_user)
        self.assertContains(
            self.client.get(reverse("ticketing:detail", args=[ticket.pk])),
            "پاسخ خصوصی مشاور",
        )
        self.client.post(reverse("ticketing:add_message", args=[ticket.pk]), {"content": "پیام پیگیری دانش‌آموز"})
        self.assertEqual(ticket.messages.get(content="پیام پیگیری دانش‌آموز").moderation_status, ModerationStatus.APPROVED)
        self.client.force_login(self.consultant)
        self.assertContains(self.client.get(reverse("ticketing:detail", args=[ticket.pk])), "پیام پیگیری دانش‌آموز")

    def test_voice_only_requires_approval_even_with_direct_link(self):
        from tempfile import TemporaryDirectory
        from django.core.files.uploadedfile import SimpleUploadedFile

        StudentConsultantAssignment.objects.create(student=self.student, consultant=self.consultant)
        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            self.client.force_login(self.student_user)
            self.client.post(reverse("counseling:private_ticket"), {
                "title": "پیام", "attachment": SimpleUploadedFile("voice.webm", b"audio", "audio/webm"),
            })
            ticket = Ticket.objects.get()
            voice = ticket.messages.get()
            self.assertEqual(voice.media_kind, "audio")
            self.assertEqual(voice.moderation_status, ModerationStatus.PENDING)
            self.client.force_login(self.consultant)
            self.assertEqual(self.client.get(voice.attachment.url).status_code, 404)
            self.client.force_login(self.moderator)
            self.assertContains(self.client.get(reverse("ticketing:moderation_queue")), voice.attachment.url)
            self.client.post(reverse("ticketing:moderate_message", args=[voice.pk]), {"decision": "approve"})
            self.client.force_login(self.consultant)
            response = self.client.get(voice.attachment.url)
            self.assertEqual(b"".join(response.streaming_content), b"audio")
            self.assertEqual(response["Content-Type"], "audio/webm")
            self.client.force_login(self.student_user)
            self.client.post(reverse("ticketing:add_message", args=[ticket.pk]), {
                "attachment": SimpleUploadedFile("reply.m4a", b"reply", "audio/mp4"),
            })
            reply = ticket.messages.latest("pk")
            self.client.force_login(self.consultant)
            self.assertNotContains(self.client.get(reverse("ticketing:detail", args=[ticket.pk])), reply.attachment.url)
            self.assertEqual(self.client.get(reply.attachment.url).status_code, 404)

    def test_private_ticket_with_attachment_still_requires_review(self):
        from tempfile import TemporaryDirectory
        from django.core.files.uploadedfile import SimpleUploadedFile

        StudentConsultantAssignment.objects.create(student=self.student, consultant=self.consultant)
        self.client.force_login(self.student_user)
        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            self.client.post(reverse("counseling:private_ticket"), {
                "title": "Private attachment", "content": "Attachment message",
                "attachment": SimpleUploadedFile("note.txt", b"attachment", content_type="text/plain"),
            })
            ticket = Ticket.objects.get()
            first_message = ticket.messages.get()
            self.assertEqual(ticket.current_queue, TicketQueue.MODERATOR)
            self.assertEqual(first_message.moderation_status, ModerationStatus.PENDING)
            self.client.force_login(self.consultant)
            self.assertEqual(self.client.get(reverse("ticketing:detail", args=[ticket.pk])).status_code, 403)
            self.client.force_login(self.moderator)
            self.client.post(reverse("ticketing:moderate_message", args=[first_message.pk]), {"decision": "approve"})
            ticket.refresh_from_db()
            self.assertEqual(ticket.current_queue, TicketQueue.CONSULTANT)
            self.client.force_login(self.consultant)
            self.assertContains(self.client.get(reverse("ticketing:detail", args=[ticket.pk])), first_message.content)

    def test_student_without_assignment_cannot_create_private_ticket(self):
        self.client.force_login(self.student_user)
        response = self.client.get(reverse("counseling:private_ticket"))
        self.assertEqual(response.status_code, 404)
