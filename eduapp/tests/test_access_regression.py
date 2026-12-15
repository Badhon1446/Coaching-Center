from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from eduapp.models import AuthUser, Batch, Course, Enrollment, Subject, Task, Teacher


class AccessRegressionTests(TestCase):
    def setUp(self):
        self.batch = Batch.objects.create(
            name='Batch Alpha',
            start_date=timezone.now(),
            seat=30,
            is_active=True,
        )
        self.teacher_user = AuthUser.objects.create_user(
            email='teacher@example.com',
            password='StrongPassword123!',
            name='Teacher One',
        )
        self.teacher = Teacher.objects.create(
            user=self.teacher_user,
            designation='Senior Lecturer',
        )
        self.batch.assign_teacher.add(self.teacher)

        self.student_user = AuthUser.objects.create_user(
            email='student@example.com',
            password='StrongPassword123!',
            name='Student One',
            batch=self.batch,
        )
        self.course = Course.objects.create(
            name='Physics Foundation',
            seats=30,
            short_description='Core physics batch',
            price=5000,
        )
        self.course.batch.add(self.batch)
        self.enrollment = Enrollment.objects.create(
            student=self.student_user,
            course=self.course,
            batch=self.batch,
            status=Enrollment.Status.APPROVED,
        )

        self.subject = Subject.objects.create(
            name='Physics',
            is_active=True,
            create_by=self.teacher_user,
        )
        self.task = Task.objects.create(
            assign_teacher=self.teacher,
            title='Kinematics HW',
            subject=self.subject,
            batch=self.batch,
            dateline=timezone.now() + timezone.timedelta(days=2),
            description='Solve chapter 1.',
        )

    def _teacher_urls(self):
        return [
            reverse('teacher:dashboard'),
            reverse('teacher:task_detail', args=[self.task.id]),
            reverse('teacher:results'),
            reverse('teacher:add_result', args=[self.task.id]),
            reverse('teacher:task_submissions', args=[self.task.id]),
            reverse('teacher:resources'),
            reverse('teacher:add_resource'),
            reverse('teacher:profile'),
            reverse('teacher:blog_create'),
        ]

    def _student_urls(self):
        return [
            reverse('student:dashboard'),
            reverse('student:tasks'),
            reverse('student:results'),
            reverse('student:library'),
            reverse('student:task_detail', args=[self.task.id]),
            reverse('student:task_submit', args=[self.task.id]),
            reverse('student:profile'),
        ]

    def test_anonymous_redirected_to_login(self):
        protected = [reverse('dashboard'), reverse('profile')] + self._teacher_urls() + self._student_urls()
        for url in protected:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f'Expected redirect for anonymous on {url}')
            self.assertIn('/login/', resp['Location'])

    def test_dashboard_redirects_per_role(self):
        self.client.force_login(self.teacher_user)
        resp = self.client.get(reverse('dashboard'))
        self.assertRedirects(resp, reverse('teacher:dashboard'))

        self.client.force_login(self.student_user)
        resp = self.client.get(reverse('dashboard'))
        self.assertRedirects(resp, reverse('student:dashboard'))

    def test_student_cannot_open_teacher_urls(self):
        self.client.force_login(self.student_user)
        for url in self._teacher_urls():
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f'Student unexpectedly accessed {url}')

    def test_teacher_cannot_open_student_urls(self):
        self.client.force_login(self.teacher_user)
        for url in self._student_urls():
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f'Teacher unexpectedly accessed {url}')

    def test_role_pages_render_without_template_or_url_errors(self):
        self.client.force_login(self.teacher_user)
        for url in self._teacher_urls():
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Teacher failed to render {url}')

        self.client.force_login(self.student_user)
        for url in self._student_urls():
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Student failed to render {url}')

        resp = self.client.get(reverse('home'))
        self.assertEqual(resp.status_code, 200)
