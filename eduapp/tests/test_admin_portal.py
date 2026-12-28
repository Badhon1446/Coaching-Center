from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from eduapp.models import AuthUser, Batch, Course, Enrollment, Teacher

PASSWORD = 'StrongPassword123!'


class AdminPortalBaseTests(TestCase):
    def setUp(self):
        self.superuser = AuthUser.objects.create_superuser(
            email='admin@example.com',
            password=PASSWORD,
            name='Portal Admin',
        )
        self.teacher_user = AuthUser.objects.create_user(
            email='teacher@example.com',
            password=PASSWORD,
            name='Teacher One',
        )
        self.teacher = Teacher.objects.create(
            user=self.teacher_user,
            designation='Senior Lecturer',
        )
        self.active_batch = Batch.objects.create(
            name='Batch Active',
            start_date=timezone.now(),
            seat=30,
            is_active=True,
        )
        self.inactive_batch = Batch.objects.create(
            name='Batch Inactive',
            start_date=timezone.now(),
            seat=20,
            is_active=False,
        )
        self.course_a = Course.objects.create(
            name='Physics',
            seats=30,
            short_description='Physics course',
            price=2000,
        )
        self.course_b = Course.objects.create(
            name='Chemistry',
            seats=30,
            short_description='Chemistry course',
            price=2000,
        )
        self.approved_student = AuthUser.objects.create_user(
            email='approved@example.com',
            password=PASSWORD,
            name='Approved Student',
        )
        self.pending_student = AuthUser.objects.create_user(
            email='pending@example.com',
            password=PASSWORD,
            name='Pending Student',
            batch=self.active_batch,
        )
        # Same student with two approved enrollments should count as 1 distinct student.
        Enrollment.objects.create(
            student=self.approved_student,
            course=self.course_a,
            batch=self.active_batch,
            status=Enrollment.Status.APPROVED,
        )
        Enrollment.objects.create(
            student=self.approved_student,
            course=self.course_b,
            batch=self.active_batch,
            status=Enrollment.Status.APPROVED,
        )
        Enrollment.objects.create(
            student=self.pending_student,
            course=self.course_a,
            batch=self.active_batch,
            status=Enrollment.Status.PENDING,
        )

    def test_anonymous_cannot_access_manage(self):
        resp = self.client.get(reverse('manage:dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp['Location'])

    def test_non_superuser_cannot_access_manage(self):
        for user in [self.pending_student, self.teacher_user]:
            self.client.force_login(user)
            resp = self.client.get(reverse('manage:dashboard'))
            self.assertRedirects(resp, reverse('dashboard'), fetch_redirect_response=False)

    def test_superuser_redirected_from_dashboard_to_manage(self):
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('dashboard'))
        self.assertRedirects(resp, reverse('manage:dashboard'))

    def test_superuser_who_is_also_teacher_redirected_to_manage(self):
        Teacher.objects.create(user=self.superuser, designation='Director')
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('dashboard'))
        self.assertRedirects(resp, reverse('manage:dashboard'))

    def test_dashboard_renders_expected_counts(self):
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('manage:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_students'], 1)
        self.assertEqual(resp.context['total_teachers'], 1)
        self.assertEqual(resp.context['active_batches'], 1)
        self.assertContains(resp, 'Admin Portal')
        self.assertContains(resp, 'Active batches')

    def test_django_default_admin_still_works(self):
        resp = self.client.get('/admin/login/')
        self.assertEqual(resp.status_code, 200)
