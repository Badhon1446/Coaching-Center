from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from eduapp.models import AuthUser, Batch, BatchSubject, Course, Enrollment, Subject, Task, Teacher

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


class AdminCoursesTests(TestCase):
    def setUp(self):
        self.superuser = AuthUser.objects.create_superuser(
            email='admin@example.com',
            password=PASSWORD,
            name='Portal Admin',
        )
        self.student = AuthUser.objects.create_user(
            email='student@example.com',
            password=PASSWORD,
            name='Student One',
        )
        self.batch_a = Batch.objects.create(
            name='Morning Batch',
            start_date=timezone.now(),
            seat=25,
            is_active=True,
        )
        self.batch_b = Batch.objects.create(
            name='Evening Batch',
            start_date=timezone.now(),
            seat=30,
            is_active=True,
        )
        self.course = Course.objects.create(
            name='Higher Math',
            seats=25,
            short_description='HSC Math',
            price=1500,
            is_published=True,
        )
        self.course.batch.add(self.batch_a)

    def test_non_superuser_blocked_from_courses_and_mutations(self):
        self.client.force_login(self.student)
        self.assertRedirects(
            self.client.get(reverse('manage:courses')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        resp = self.client.post(reverse('manage:course_fee', args=[self.course.id]), {'price': '999'})
        self.assertRedirects(resp, reverse('dashboard'), fetch_redirect_response=False)
        self.course.refresh_from_db()
        self.assertEqual(self.course.price, 1500)

    def test_courses_list_and_inline_fee_edit(self):
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('manage:courses'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Higher Math')
        self.assertContains(resp, 'Morning Batch')

        # Valid whole number >= 0 (including 0)
        ajax_headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        resp = self.client.post(
            reverse('manage:course_fee', args=[self.course.id]),
            {'price': '2200'},
            **ajax_headers,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertJSONEqual(
            resp.content,
            {'ok': True, 'price': 2200, 'formatted_price': '৳2,200', 'message': 'Saved'},
        )
        self.course.refresh_from_db()
        self.assertEqual(self.course.price, 2200)

        resp_zero = self.client.post(
            reverse('manage:course_fee', args=[self.course.id]),
            {'price': '0'},
            **ajax_headers,
        )
        self.assertEqual(resp_zero.status_code, 200)
        self.course.refresh_from_db()
        self.assertEqual(self.course.price, 0)

    def test_invalid_fee_rejected_and_old_value_preserved(self):
        self.client.force_login(self.superuser)
        ajax_headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}

        for bad in ['-100', '12.5', 'abc', '', '  ']:
            resp = self.client.post(
                reverse('manage:course_fee', args=[self.course.id]),
                {'price': bad},
                **ajax_headers,
            )
            self.assertEqual(resp.status_code, 400, f'Expected 400 for price={bad!r}')
            data = resp.json()
            self.assertFalse(data['ok'])
            self.assertEqual(data['old_price'], 1500)
            self.course.refresh_from_db()
            self.assertEqual(self.course.price, 1500)

        # GET not allowed on mutation endpoint
        self.assertEqual(
            self.client.get(reverse('manage:course_fee', args=[self.course.id])).status_code,
            405,
        )

    def test_toggle_published_and_update_seats_and_batches(self):
        self.client.force_login(self.superuser)
        ajax_headers = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}

        resp = self.client.post(
            reverse('manage:course_toggle_published', args=[self.course.id]),
            **ajax_headers,
        )
        self.assertEqual(resp.status_code, 200)
        self.course.refresh_from_db()
        self.assertFalse(self.course.is_published)

        # Update seats, published, and linked batches
        resp = self.client.post(
            reverse('manage:course_update', args=[self.course.id]),
            {
                'seats': '40',
                'is_published': 'on',
                'batches': [str(self.batch_b.id)],
            },
        )
        self.assertRedirects(resp, reverse('manage:courses'))
        self.course.refresh_from_db()
        self.assertEqual(self.course.seats, 40)
        self.assertTrue(self.course.is_published)
        self.assertEqual(list(self.course.batch.values_list('id', flat=True)), [self.batch_b.id])

        # Reject invalid negative seats
        self.client.post(
            reverse('manage:course_update', args=[self.course.id]),
            {'seats': '-5', 'batches': []},
        )
        self.course.refresh_from_db()
        self.assertEqual(self.course.seats, 40)


class AdminTeachersTests(TestCase):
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
        self.other_user = AuthUser.objects.create_user(
            email='candidate@example.com',
            password=PASSWORD,
            name='Candidate User',
        )
        self.batch_a = Batch.objects.create(
            name='Batch Alpha',
            start_date=timezone.now(),
            seat=30,
            is_active=True,
        )
        self.batch_b = Batch.objects.create(
            name='Batch Beta',
            start_date=timezone.now(),
            seat=25,
            is_active=True,
        )
        self.subject = Subject.objects.create(
            name='Physics',
            is_active=True,
            create_by=self.superuser,
        )

    def test_non_superuser_blocked_from_teachers(self):
        self.client.force_login(self.other_user)
        self.assertRedirects(
            self.client.get(reverse('manage:teachers')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        resp = self.client.post(
            reverse('manage:teacher_toggle_batch', args=[self.teacher.id, self.batch_a.id]),
        )
        self.assertRedirects(resp, reverse('dashboard'), fetch_redirect_response=False)
        self.assertFalse(self.batch_a.assign_teacher.filter(id=self.teacher.id).exists())

    def test_teachers_list_and_add_existing_and_new_user(self):
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('manage:teachers'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Teacher One')
        self.assertContains(resp, 'Batch Alpha')

        # Add existing user as teacher
        resp = self.client.post(reverse('manage:teacher_add'), {
            'mode': 'existing',
            'existing_user_id': str(self.other_user.id),
            'designation': 'Assistant Lecturer',
        })
        self.assertRedirects(resp, reverse('manage:teachers'))
        self.assertTrue(Teacher.objects.filter(user=self.other_user, designation='Assistant Lecturer').exists())

        # Create new user and teacher
        resp = self.client.post(reverse('manage:teacher_add'), {
            'mode': 'new',
            'name': 'New Teacher',
            'email': 'newteacher@example.com',
            'phone': '01711223344',
            'password': PASSWORD,
            'designation': 'Math Instructor',
        })
        self.assertRedirects(resp, reverse('manage:teachers'))
        new_user = AuthUser.objects.get(email='newteacher@example.com')
        self.assertTrue(Teacher.objects.filter(user=new_user, designation='Math Instructor').exists())

        # Duplicate email rejected
        before_count = Teacher.objects.count()
        self.client.post(reverse('manage:teacher_add'), {
            'mode': 'new',
            'name': 'Dup',
            'email': 'newteacher@example.com',
            'password': PASSWORD,
            'designation': 'Dup',
        })
        self.assertEqual(Teacher.objects.count(), before_count)

    def test_teacher_batch_toggle_and_undo(self):
        self.client.force_login(self.superuser)
        ajax = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        url = reverse('manage:teacher_toggle_batch', args=[self.teacher.id, self.batch_a.id])

        # Assign
        resp = self.client.post(url, **ajax)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['assigned'])
        self.assertTrue(self.batch_a.assign_teacher.filter(id=self.teacher.id).exists())

        # Remove (no dependencies)
        resp = self.client.post(url, **ajax)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()['assigned'])
        self.assertFalse(self.batch_a.assign_teacher.filter(id=self.teacher.id).exists())

        # Undo (re-assign with explicit action)
        resp = self.client.post(url, {'action': 'assign'}, **ajax)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['assigned'])
        self.assertTrue(self.batch_a.assign_teacher.filter(id=self.teacher.id).exists())

    def test_teacher_batch_removal_requires_confirm_when_dependencies_exist(self):
        self.batch_b.assign_teacher.add(self.teacher)
        BatchSubject.objects.create(batch=self.batch_b, subject=self.subject, teacher=self.teacher)
        Task.objects.create(
            assign_teacher=self.teacher,
            title='Lab 1',
            subject=self.subject,
            batch=self.batch_b,
            dateline=timezone.now() + timezone.timedelta(days=1),
            description='Do lab',
        )

        self.client.force_login(self.superuser)
        ajax = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        url = reverse('manage:teacher_toggle_batch', args=[self.teacher.id, self.batch_b.id])

        # First attempt without confirmed=1 must be blocked with 409
        resp = self.client.post(url, **ajax)
        self.assertEqual(resp.status_code, 409)
        data = resp.json()
        self.assertTrue(data['needs_confirm'])
        self.assertEqual(data['bs_count'], 1)
        self.assertEqual(data['task_count'], 1)
        self.assertTrue(self.batch_b.assign_teacher.filter(id=self.teacher.id).exists())

        # Confirmed removal succeeds
        resp = self.client.post(url, {'action': 'remove', 'confirmed': '1'}, **ajax)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()['assigned'])
        self.assertFalse(self.batch_b.assign_teacher.filter(id=self.teacher.id).exists())
