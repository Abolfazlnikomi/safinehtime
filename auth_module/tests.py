from django.contrib.messages import get_messages
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from assignments_module.models import Assignment, Submission
from users_module.models import FieldOfStudy, Grade, Province, School

from .decorators import role_required
from .models import Student, User, UserRole


class RoleRequiredTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def decorated_view(self):
        @role_required(UserRole.CONSULTANT)
        def view(request):
            return HttpResponse("ok")

        return view

    def test_anonymous_user_is_redirected_to_login(self):
        request = self.factory.get("/protected/")
        request.user = AnonymousUser()
        response = self.decorated_view()(request)
        self.assertEqual(response.status_code, 302)

    def test_wrong_role_gets_permission_denied(self):
        request = self.factory.get("/protected/")
        request.user = User(username="student", role=UserRole.STUDENT)
        with self.assertRaises(PermissionDenied):
            self.decorated_view()(request)

    def test_allowed_role_and_superuser_can_enter(self):
        request = self.factory.get("/protected/")
        request.user = User(username="consultant", role=UserRole.CONSULTANT)
        self.assertEqual(self.decorated_view()(request).status_code, 200)

        request.user = User(username="root", role=UserRole.STUDENT, is_superuser=True)
        self.assertEqual(self.decorated_view()(request).status_code, 200)


class LogoutTests(TestCase):
    def test_logout_works_with_post(self):
        user = User.objects.create_user(username="logout-user", password="pass12345")
        self.client.force_login(user)

        response = self.client.post(reverse("auth_module:logout"))

        self.assertRedirects(response, reverse("auth_module:login"))
        self.assertNotIn("_auth_user_id", self.client.session)


class UserBulkDeleteTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin-user",
            password="pass12345",
            role=UserRole.ADMIN,
            is_staff=True,
        )
        self.target = User.objects.create_user(
            username="delete-me",
            password="pass12345",
        )
        self.superuser = User.objects.create_superuser(
            username="protected-root",
            password="pass12345",
        )
        self.client.force_login(self.admin)

    def test_admin_can_delete_selected_user(self):
        response = self.client.post(
            reverse("auth_module:user-bulk"),
            {"action": "delete", "scope": "selected", "user_ids": [self.target.pk]},
        )

        self.assertRedirects(response, reverse("auth_module:user-management"))
        self.assertFalse(User.objects.filter(pk=self.target.pk).exists())

    def test_admin_cannot_delete_self_or_superuser(self):
        self.client.post(
            reverse("auth_module:user-bulk"),
            {
                "action": "delete",
                "scope": "selected",
                "user_ids": [self.admin.pk, self.superuser.pk],
            },
        )

        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.superuser.pk).exists())

    def make_submission(self):
        student_user = User.objects.create_user(username="bulk-student", role=UserRole.STUDENT)
        creator = User.objects.create_user(username="bulk-creator", role=UserRole.CONSULTANT)
        province = Province.objects.create(name="Bulk province")
        school = School.objects.create(name="Bulk school", province=province)
        grade = Grade.objects.create(title="Bulk grade", school=school)
        field = FieldOfStudy.objects.create(title="Bulk field", grade=grade)
        student = Student.objects.create(user=student_user, field=field)
        assignment = Assignment.objects.create(
            title="Bulk assignment", creator=creator, attachment="assignment.txt",
            original_filename="assignment.txt", deadline=timezone.now(), max_score=20,
        )
        return Submission.objects.create(
            assignment=assignment, student=student, attachment="submission.txt",
            original_filename="submission.txt", score=18,
        )

    def test_delete_skips_student_with_submission_and_assignment_creator(self):
        submission = self.make_submission()
        protected_ids = [submission.student.user_id, submission.assignment.creator_id]

        response = self.client.post(
            reverse("auth_module:user-bulk"),
            {"action": "delete", "scope": "selected", "user_ids": [*protected_ids, self.target.pk]},
        )

        self.assertRedirects(response, reverse("auth_module:user-management"))
        self.assertFalse(User.objects.filter(pk=self.target.pk).exists())
        self.assertEqual(User.objects.filter(pk__in=protected_ids, is_active=True).count(), 2)
        submission.refresh_from_db()
        self.assertEqual(submission.score, 18)
        notices = {notice.tags: str(notice) for notice in get_messages(response.wsgi_request)}
        self.assertIn("1 حساب", notices["success"])
        self.assertIn("2 حساب", notices["warning"])
        self.assertIn("غیرفعال‌سازی", notices["warning"])

    def test_filtered_delete_with_student_profile_join_respects_scope(self):
        submission = self.make_submission()
        field = submission.student.field
        other_user = User.objects.create_user(username="bulk-other", role=UserRole.STUDENT)
        other_profile = Student.objects.create(user=other_user, field=field)
        Student.objects.create(user=other_user, field=field)

        response = self.client.post(
            reverse("auth_module:user-bulk"),
            {"action": "delete", "scope": "filtered", "filter_query": f"field={field.pk}"},
        )

        self.assertRedirects(response, reverse("auth_module:user-management"))
        self.assertFalse(User.objects.filter(pk=other_user.pk).exists())
        self.assertFalse(Student.objects.filter(pk=other_profile.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.target.pk).exists())
        self.assertTrue(Submission.objects.filter(pk=submission.pk).exists())
        notices = {notice.tags: str(notice) for notice in get_messages(response.wsgi_request)}
        self.assertIn("1 حساب", notices["success"])
        self.assertIn("1 حساب", notices["warning"])

    def test_protected_student_can_be_deactivated_without_losing_submission(self):
        submission = self.make_submission()
        student_user = submission.student.user
        response = self.client.post(
            reverse("auth_module:user-bulk"),
            {"action": "deactivate", "scope": "selected", "user_ids": [student_user.pk]},
        )

        self.assertRedirects(response, reverse("auth_module:user-management"))
        student_user.refresh_from_db()
        self.assertFalse(student_user.is_active)
        self.assertTrue(Submission.objects.filter(pk=submission.pk).exists())

    def test_non_admin_staff_cannot_delete_users(self):
        staff = User.objects.create_user(username="bulk-staff", is_staff=True, role=UserRole.CONSULTANT)
        self.client.force_login(staff)
        response = self.client.post(
            reverse("auth_module:user-bulk"),
            {"action": "delete", "scope": "selected", "user_ids": [self.target.pk]},
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.target.pk).exists())
