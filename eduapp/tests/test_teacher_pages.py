import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from eduapp.models import (
    AuthUser,
    Batch,
    BatchSubject,
    BlogPost,
    Subject,
    Task,
    TaskIssu,
    TaskSubmissions,
    Teacher,
)

PASSWORD = 'StrongPassword123!'


class TeacherPagesTests(TestCase):
    """Every teacher page renders, and the task create/edit/delete flow works."""

    def setUp(self):
        admin = AuthUser.objects.create_superuser('admin@example.com', PASSWORD, name='Admin')
        self.batch = Batch.objects.create(name='Batch A', start_date=timezone.now(), seat=30, is_active=True)
        self.subject = Subject.objects.create(name='Math', create_by=admin, is_active=True)

        teacher_user = AuthUser.objects.create_user('teacher@example.com', PASSWORD, name='Mr Teacher')
        self.teacher = Teacher.objects.create(user=teacher_user, designation='Senior')
        self.batch.assign_teacher.add(self.teacher)
        BatchSubject.objects.create(batch=self.batch, subject=self.subject, teacher=self.teacher)

        self.student = AuthUser.objects.create_user('student@example.com', PASSWORD, name='Stu', batch=self.batch)
        self.task = Task.objects.create(
            assign_teacher=self.teacher, title='Homework 1', subject=self.subject, batch=self.batch,
            dateline=timezone.now() - datetime.timedelta(days=2), description='Solve chapter 1',
        )
        TaskSubmissions.objects.create(student=self.student, task=self.task, answer='my answer')
        TaskIssu.objects.create(task=self.task, student=self.student, issu='I am stuck on Q3')
        self.post = BlogPost.objects.create(author=self.teacher, title='Exam Notice', content='x', status='published')

        self.client.login(email='teacher@example.com', password=PASSWORD)

    def test_every_teacher_page_renders(self):
        urls = [
            reverse('teacher:dashboard'),
            reverse('teacher:tasks'),
            reverse('teacher:task_detail', args=[self.task.id]),
            reverse('teacher:submissions'),
            reverse('teacher:task_submissions', args=[self.task.id]),
            reverse('teacher:results'),
            reverse('teacher:add_result', args=[self.task.id]),
            reverse('teacher:resources'),
            reverse('teacher:add_resource'),
            reverse('teacher:issues'),
            reverse('teacher:profile'),
            reverse('teacher:blog'),
            reverse('teacher:blog_create'),
            reverse('teacher:blog_edit', args=[self.post.slug]),
            reverse('teacher:blog_delete', args=[self.post.slug]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_pages_show_real_data(self):
        self.assertContains(self.client.get(reverse('teacher:dashboard')), 'Homework 1')
        self.assertContains(self.client.get(reverse('teacher:tasks')), 'Overdue')
        self.assertContains(self.client.get(reverse('teacher:issues')), 'I am stuck on Q3')
        self.assertContains(self.client.get(reverse('teacher:blog')), 'Exam Notice')
        detail = self.client.get(reverse('teacher:task_detail', args=[self.task.id]))
        self.assertContains(detail, 'Solve chapter 1')
        self.assertContains(detail, 'I am stuck on Q3')

    def test_all_submissions_page_has_header_without_a_task(self):
        response = self.client.get(reverse('teacher:submissions'))
        self.assertContains(response, 'Answers from all your tasks')
        self.assertContains(response, 'Homework 1')

    def test_dashboard_uses_one_shared_modal_not_one_per_task(self):
        for i in range(5):
            Task.objects.create(
                assign_teacher=self.teacher, title=f'Extra {i}', subject=self.subject, batch=self.batch,
                dateline=timezone.now(), description='',
            )
        html = self.client.get(reverse('teacher:tasks')).content.decode()
        self.assertEqual(html.count('id="task-edit-tpl"'), 1)
        self.assertEqual(html.count('id="task-delete-tpl"'), 1)
        self.assertEqual(html.count('id="shared-modal"'), 1)

    def test_task_create_update_delete_flow(self):
        self.client.post(reverse('teacher:task_create'), {
            'title': 'New Task', 'subject': self.subject.id, 'batch': self.batch.id,
            'dateline': '2030-01-01', 'description': 'abc',
        })
        task = Task.objects.get(title='New Task')

        self.client.post(reverse('teacher:task_update', args=[task.id]), {
            'title': 'Edited', 'dateline': '2030-02-02', 'description': 'zzz',
        })
        task.refresh_from_db()
        self.assertEqual(task.title, 'Edited')

        self.assertEqual(self.client.get(reverse('teacher:task_delete', args=[task.id])).status_code, 405)
        self.client.post(reverse('teacher:task_delete', args=[task.id]))
        self.assertFalse(Task.objects.filter(id=task.id).exists())

    def test_teacher_cannot_touch_another_teachers_task(self):
        other_user = AuthUser.objects.create_user('other@example.com', PASSWORD, name='Other')
        other = Teacher.objects.create(user=other_user, designation='x')
        foreign = Task.objects.create(
            assign_teacher=other, title='Not mine', subject=self.subject, batch=self.batch,
            dateline=timezone.now(), description='',
        )
        self.assertEqual(self.client.get(reverse('teacher:task_detail', args=[foreign.id])).status_code, 404)
        self.client.post(reverse('teacher:task_delete', args=[foreign.id]))
        self.assertTrue(Task.objects.filter(id=foreign.id).exists())

    def test_student_cannot_open_new_teacher_pages(self):
        self.client.logout()
        self.client.login(email='student@example.com', password=PASSWORD)
        for name in ['tasks', 'issues', 'blog', 'dashboard']:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(f'teacher:{name}')).status_code, 302)
