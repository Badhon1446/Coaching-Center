from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from eduapp.models import AuthUser, Batch, BatchSubject, BlogPost, Course, Enrollment, Invoice, Resource, Result, Subject, Task, Teacher
from eduapp.services.billing import (
    compute_seat_info,
    current_dhaka_month,
    generate_monthly_invoices,
    get_admissions_last_12_months,
    get_batch_summaries,
    get_seats_chart_data,
    shift_month,
    total_approved_students_count,
)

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


class AdminBatchesAndSeatLogicTests(TestCase):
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
        self.teacher = Teacher.objects.create(user=self.teacher_user, designation='Lecturer')

        self.batch_open = Batch.objects.create(
            name='Open Batch', start_date=timezone.now(), seat=30, is_active=True,
        )
        self.batch_nearly = Batch.objects.create(
            name='Nearly Full Batch', start_date=timezone.now(), seat=10, is_active=True,
        )
        self.batch_full = Batch.objects.create(
            name='Full Batch', start_date=timezone.now(), seat=2, is_active=True,
        )
        self.batch_full.assign_teacher.add(self.teacher)

        self.course_a = Course.objects.create(
            name='Math 101', seats=30, short_description='Math', price=1500,
        )
        self.course_b = Course.objects.create(
            name='Physics 101', seats=30, short_description='Physics', price=1800,
        )
        self.course_a.batch.add(self.batch_full, self.batch_nearly, self.batch_open)
        self.course_b.batch.add(self.batch_full)

        # Two distinct approved students in batch_full (s1 enrolled in two courses -> counts as 1!)
        self.s1 = AuthUser.objects.create_user(
            email='s1@example.com', password=PASSWORD, name='Student One', phone='01710000001',
        )
        self.s2 = AuthUser.objects.create_user(
            email='s2@example.com', password=PASSWORD, name='Student Two', phone='01710000002',
        )
        # Pending student & AuthUser.batch legacy field set -> must NOT count!
        self.s_pending = AuthUser.objects.create_user(
            email='pending@example.com', password=PASSWORD, name='Pending Stu', batch=self.batch_open,
        )

        Enrollment.objects.create(student=self.s1, course=self.course_a, batch=self.batch_full, status=Enrollment.Status.APPROVED)
        Enrollment.objects.create(student=self.s1, course=self.course_b, batch=self.batch_full, status=Enrollment.Status.APPROVED)
        Enrollment.objects.create(student=self.s2, course=self.course_a, batch=self.batch_full, status=Enrollment.Status.APPROVED)
        Enrollment.objects.create(student=self.s_pending, course=self.course_a, batch=self.batch_open, status=Enrollment.Status.PENDING)

        # Fill 9 of 10 seats in batch_nearly (1 free <= 10% of 10 -> nearly full)
        for idx in range(9):
            stu = AuthUser.objects.create_user(
                email=f'n{idx}@example.com', password=PASSWORD, name=f'Nearly {idx}',
            )
            Enrollment.objects.create(student=stu, course=self.course_a, batch=self.batch_nearly, status=Enrollment.Status.APPROVED)

    def test_seat_math_and_batch_student_count_rule(self):
        # s1 (2 courses) + s2 = 2 distinct students in batch_full
        self.assertEqual(self.batch_full.student_count(), 2)
        self.assertEqual(self.batch_full.available_seat(), 0)
        # s_pending has AuthUser.batch=batch_open and pending enrollment -> 0 approved!
        self.assertEqual(self.batch_open.student_count(), 0)
        self.assertEqual(self.batch_open.available_seat(), 30)
        # Total approved students = s1, s2, + 9 in nearly = 11
        self.assertEqual(total_approved_students_count(), 11)

        full_info = compute_seat_info(2, 2)
        self.assertTrue(full_info['is_full'])
        self.assertFalse(full_info['is_nearly_full'])

        # 10 seats, 9 filled -> 1 free <= 10% (1) -> nearly full
        nearly_info = compute_seat_info(10, 9)
        self.assertFalse(nearly_info['is_full'])
        self.assertTrue(nearly_info['is_nearly_full'])

        # Small batch: 5 seats, 4 filled -> 1 free <= max(1, 0) = 1 -> nearly full
        small_nearly = compute_seat_info(5, 4)
        self.assertTrue(small_nearly['is_nearly_full'])
        small_ok = compute_seat_info(5, 3)
        self.assertFalse(small_ok['is_nearly_full'])

    def test_batches_page_and_batch_detail_student_list(self):
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('manage:batches'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Full Batch')
        self.assertContains(resp, 'Nearly Full Batch')
        self.assertContains(resp, 'Teacher One')
        self.assertContains(resp, 'Full')
        self.assertContains(resp, 'Nearly full')

        # Shared summary matches Batch.student_count()
        summary_map = {row['batch'].id: row for row in get_batch_summaries()}
        self.assertEqual(summary_map[self.batch_full.id]['enrolled'], 2)
        self.assertEqual(summary_map[self.batch_full.id]['free'], 0)

        # Detail page shows distinct students in that batch, ignores pending
        detail = self.client.get(reverse('manage:batch_detail', args=[self.batch_full.id]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'Student One')
        self.assertContains(detail, '01710000001')
        self.assertContains(detail, 'Student Two')
        self.assertEqual(len(detail.context['student_rows']), 2)

        open_detail = self.client.get(reverse('manage:batch_detail', args=[self.batch_open.id]))
        self.assertNotContains(open_detail, 'Pending Stu')

    def test_non_superuser_blocked_from_batches(self):
        self.client.force_login(self.s1)
        self.assertRedirects(
            self.client.get(reverse('manage:batches')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.get(reverse('manage:batch_detail', args=[self.batch_full.id])),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )


class AdminEnrollmentsTests(TestCase):
    def setUp(self):
        self.superuser = AuthUser.objects.create_superuser(
            email='admin@example.com',
            password=PASSWORD,
            name='Portal Admin',
        )
        self.batch_full = Batch.objects.create(
            name='Batch A Full',
            start_date=timezone.now(),
            seat=1,
            is_active=True,
        )
        self.batch_open = Batch.objects.create(
            name='Batch B Open',
            start_date=timezone.now(),
            seat=5,
            is_active=True,
        )
        self.batch_unlinked = Batch.objects.create(
            name='Batch C Unlinked',
            start_date=timezone.now(),
            seat=5,
            is_active=True,
        )
        self.course = Course.objects.create(
            name='Biology HSC',
            seats=10,
            short_description='Biology',
            price=1800,
        )
        self.course.batch.add(self.batch_full, self.batch_open)

        self.existing_stu = AuthUser.objects.create_user(
            email='existing@example.com', password=PASSWORD, name='Existing Stu', batch=self.batch_full,
        )
        Enrollment.objects.create(
            student=self.existing_stu,
            course=self.course,
            batch=self.batch_full,
            status=Enrollment.Status.APPROVED,
            approved_at=timezone.now(),
        )

        self.pending_stu = AuthUser.objects.create_user(
            email='applicant@example.com', password=PASSWORD, name='Applicant One', phone='01799998888',
        )
        self.pending_enrollment = Enrollment.objects.create(
            student=self.pending_stu,
            course=self.course,
            status=Enrollment.Status.PENDING,
        )

    def test_pending_badge_dashboard_card_and_preselected_free_batch(self):
        self.client.force_login(self.superuser)

        dash = self.client.get(reverse('manage:dashboard'))
        self.assertEqual(dash.context['pending_enrollments'], 1)
        self.assertContains(dash, 'Pending enrollments')

        resp = self.client.get(reverse('manage:enrollments'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Applicant One')
        self.assertNotContains(resp, 'Batch C Unlinked')

        row = resp.context['rows'][0]
        # Batch A Full has 0 free seats, so Batch B Open (first with a free seat) is preselected
        self.assertEqual(row['selected_batch_id'], self.batch_open.id)

    def test_approve_blocks_when_batch_full_or_unlinked(self):
        self.client.force_login(self.superuser)

        # Trying to approve into full batch fails and keeps status pending
        resp = self.client.post(
            reverse('manage:enrollment_approve', args=[self.pending_enrollment.id]),
            {'batch_id': str(self.batch_full.id)},
            follow=True,
        )
        self.assertContains(resp, 'is full')
        self.pending_enrollment.refresh_from_db()
        self.assertEqual(self.pending_enrollment.status, Enrollment.Status.PENDING)
        self.assertIsNone(self.pending_enrollment.approved_at)

        # Trying to approve into batch not linked to course fails
        resp = self.client.post(
            reverse('manage:enrollment_approve', args=[self.pending_enrollment.id]),
            {'batch_id': str(self.batch_unlinked.id)},
            follow=True,
        )
        self.assertContains(resp, 'not linked')
        self.pending_enrollment.refresh_from_db()
        self.assertEqual(self.pending_enrollment.status, Enrollment.Status.PENDING)

    def test_approve_sets_status_batch_approved_at_and_student_batch(self):
        self.client.force_login(self.superuser)
        resp = self.client.post(
            reverse('manage:enrollment_approve', args=[self.pending_enrollment.id]),
            {'batch_id': str(self.batch_open.id)},
        )
        self.assertRedirects(resp, reverse('manage:enrollments'))

        self.pending_enrollment.refresh_from_db()
        self.pending_stu.refresh_from_db()
        self.assertEqual(self.pending_enrollment.status, Enrollment.Status.APPROVED)
        self.assertEqual(self.pending_enrollment.batch, self.batch_open)
        self.assertIsNotNone(self.pending_enrollment.approved_at)
        self.assertEqual(self.pending_stu.batch, self.batch_open)

        # Approved tab shows the record
        approved_page = self.client.get(reverse('manage:enrollments') + '?tab=approved')
        self.assertContains(approved_page, 'Applicant One')

    def test_reject_enrollment_and_non_superuser_blocked(self):
        self.client.force_login(self.pending_stu)
        resp = self.client.post(reverse('manage:enrollment_reject', args=[self.pending_enrollment.id]))
        self.assertRedirects(resp, reverse('dashboard'), fetch_redirect_response=False)
        self.pending_enrollment.refresh_from_db()
        self.assertEqual(self.pending_enrollment.status, Enrollment.Status.PENDING)

        self.client.force_login(self.superuser)
        resp = self.client.post(reverse('manage:enrollment_reject', args=[self.pending_enrollment.id]))
        self.assertRedirects(resp, reverse('manage:enrollments'))
        self.pending_enrollment.refresh_from_db()
        self.assertEqual(self.pending_enrollment.status, Enrollment.Status.REJECTED)

        rejected_page = self.client.get(reverse('manage:enrollments') + '?tab=rejected')
        self.assertContains(rejected_page, 'Applicant One')


class AdminStudentsTests(TestCase):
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
        Teacher.objects.create(user=self.teacher_user, designation='Lecturer')

        self.batch_a = Batch.objects.create(
            name='Batch Alpha', start_date=timezone.now(), seat=20, is_active=True,
        )
        self.batch_b = Batch.objects.create(
            name='Batch Beta', start_date=timezone.now(), seat=20, is_active=True,
        )
        self.course = Course.objects.create(
            name='Chemistry', seats=20, short_description='Chem', price=1600,
        )
        self.course.batch.add(self.batch_a, self.batch_b)

        self.stu_a = AuthUser.objects.create_user(
            email='rahat@example.com', password=PASSWORD, name='Rahat Karim', phone='01711111111', address='Dhaka',
        )
        self.stu_b = AuthUser.objects.create_user(
            email='nadia@example.com', password=PASSWORD, name='Nadia Islam', phone='01822222222',
            batch=self.batch_a,  # Legacy field only; pending enrollment -> must NOT match batch_a filter!
        )
        Enrollment.objects.create(
            student=self.stu_a,
            course=self.course,
            batch=self.batch_a,
            status=Enrollment.Status.APPROVED,
            approved_at=timezone.now(),
        )
        Enrollment.objects.create(
            student=self.stu_b,
            course=self.course,
            batch=self.batch_a,
            status=Enrollment.Status.PENDING,
        )

    def test_students_search_and_approved_batch_filter(self):
        self.client.force_login(self.superuser)

        resp = self.client.get(reverse('manage:students'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Rahat Karim')
        self.assertContains(resp, 'Nadia Islam')
        self.assertNotContains(resp, 'Teacher One')

        # Search by phone
        resp_q = self.client.get(reverse('manage:students') + '?q=01822222222')
        self.assertContains(resp_q, 'Nadia Islam')
        self.assertNotContains(resp_q, 'Rahat Karim')

        # Batch filter matches approved enrollments only, not AuthUser.batch
        resp_batch = self.client.get(reverse('manage:students') + f'?batch={self.batch_a.id}')
        self.assertContains(resp_batch, 'Rahat Karim')
        self.assertNotContains(resp_batch, 'Nadia Islam')

    def test_edit_and_toggle_active_and_validation(self):
        self.client.force_login(self.superuser)

        # Invalid empty name or >11 phone rejected
        self.client.post(reverse('manage:student_edit', args=[self.stu_a.id]), {
            'name': '', 'phone': '01711111111', 'address': 'Sylhet',
        })
        self.stu_a.refresh_from_db()
        self.assertEqual(self.stu_a.name, 'Rahat Karim')

        self.client.post(reverse('manage:student_edit', args=[self.stu_a.id]), {
            'name': 'Rahat Updated', 'phone': '01711111111222', 'address': 'Sylhet',
        })
        self.stu_a.refresh_from_db()
        self.assertEqual(self.stu_a.name, 'Rahat Karim')

        # Valid edit
        resp = self.client.post(reverse('manage:student_edit', args=[self.stu_a.id]), {
            'name': 'Rahat Updated', 'phone': '01799990000', 'address': 'Chattogram',
        })
        self.assertRedirects(resp, reverse('manage:students'))
        self.stu_a.refresh_from_db()
        self.assertEqual(self.stu_a.name, 'Rahat Updated')
        self.assertEqual(self.stu_a.phone, '01799990000')
        self.assertEqual(self.stu_a.address, 'Chattogram')

        # Toggle active -> inactive -> active
        self.client.post(reverse('manage:student_toggle_active', args=[self.stu_a.id]))
        self.stu_a.refresh_from_db()
        self.assertFalse(self.stu_a.is_active)

        self.client.post(reverse('manage:student_toggle_active', args=[self.stu_a.id]))
        self.stu_a.refresh_from_db()
        self.assertTrue(self.stu_a.is_active)

    def test_non_superuser_blocked_from_students(self):
        self.client.force_login(self.stu_a)
        self.assertRedirects(
            self.client.get(reverse('manage:students')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        self.client.post(reverse('manage:student_toggle_active', args=[self.stu_b.id]))
        self.stu_b.refresh_from_db()
        self.assertTrue(self.stu_b.is_active)


class AdminDashboardChartsTests(TestCase):
    def setUp(self):
        self.superuser = AuthUser.objects.create_superuser(
            email='admin@example.com',
            password=PASSWORD,
            name='Portal Admin',
        )
        self.batch = Batch.objects.create(
            name='Chart Batch', start_date=timezone.now(), seat=10, is_active=True,
        )
        self.course = Course.objects.create(
            name='Biology', seats=10, short_description='Bio', price=1500,
        )
        self.course.batch.add(self.batch)

    def test_empty_charts_render_empty_states(self):
        self.batch.delete()
        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('manage:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.context['seats_chart_data']['has_data'])
        self.assertFalse(resp.context['admissions_chart_data']['has_data'])
        self.assertContains(resp, 'No batches to display')
        self.assertContains(resp, 'No admissions recorded yet')
        self.assertContains(resp, 'id="seats-chart-data"')
        self.assertContains(resp, 'id="admissions-chart-data"')
        self.assertContains(resp, 'chart.js@4.4.7')

    def test_seats_and_admissions_chart_payloads(self):
        now = timezone.now()
        this_month = current_dhaka_month()
        prev_month = shift_month(this_month, -1)
        old_month = shift_month(this_month, -14)

        s1 = AuthUser.objects.create_user(email='c1@example.com', password=PASSWORD, name='C1')
        s2 = AuthUser.objects.create_user(email='c2@example.com', password=PASSWORD, name='C2')
        s3 = AuthUser.objects.create_user(email='c3@example.com', password=PASSWORD, name='C3')
        s_pend = AuthUser.objects.create_user(email='cp@example.com', password=PASSWORD, name='CP')

        c2 = Course.objects.create(name='Physics', seats=10, short_description='Phy', price=1500)
        c3 = Course.objects.create(name='Math', seats=10, short_description='Math', price=1500)

        Enrollment.objects.create(
            student=s1, course=self.course, batch=self.batch,
            status=Enrollment.Status.APPROVED, approved_at=now,
        )
        Enrollment.objects.create(
            student=s2, course=c2, batch=self.batch,
            status=Enrollment.Status.APPROVED,
            approved_at=timezone.make_aware(timezone.datetime(prev_month.year, prev_month.month, 15, 10, 0)),
        )
        # Older than 12 months should be excluded from admissions chart
        Enrollment.objects.create(
            student=s3, course=c3, batch=self.batch,
            status=Enrollment.Status.APPROVED,
            approved_at=timezone.make_aware(timezone.datetime(old_month.year, old_month.month, 10, 10, 0)),
        )
        # Pending should not count in seats or admissions
        Enrollment.objects.create(
            student=s_pend, course=self.course, batch=self.batch,
            status=Enrollment.Status.PENDING,
        )

        seats = get_seats_chart_data()
        self.assertTrue(seats['has_data'])
        self.assertEqual(seats['labels'], ['Chart Batch'])
        self.assertEqual(seats['filled'], [3])
        self.assertEqual(seats['free'], [7])

        admissions = get_admissions_last_12_months()
        self.assertTrue(admissions['has_data'])
        self.assertEqual(len(admissions['labels']), 12)
        self.assertEqual(len(admissions['values']), 12)
        self.assertEqual(sum(admissions['values']), 2)
        self.assertEqual(admissions['values'][-1], 1)
        self.assertEqual(admissions['values'][-2], 1)

        self.client.force_login(self.superuser)
        resp = self.client.get(reverse('manage:dashboard'))
        self.assertContains(resp, 'id="seats-chart"')
        self.assertContains(resp, 'id="admissions-chart"')


class AdminBatchCrudTests(TestCase):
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
        self.teacher_user = AuthUser.objects.create_user(
            email='teacher@example.com',
            password=PASSWORD,
            name='Teacher One',
        )
        self.teacher = Teacher.objects.create(user=self.teacher_user, designation='Lecturer')
        self.subject = Subject.objects.create(name='Physics', is_active=True, create_by=self.superuser)
        self.course_a = Course.objects.create(
            name='Physics HSC', seats=30, short_description='Physics', price=2000, is_published=True,
        )
        self.course_b = Course.objects.create(
            name='Chemistry HSC', seats=30, short_description='Chemistry', price=2200, is_published=True,
        )

    def test_non_superuser_blocked_from_batch_mutations(self):
        batch = Batch.objects.create(name='Keep Me', start_date=timezone.now(), seat=10, is_active=True)
        self.client.force_login(self.student)

        for url, data in [
            (reverse('manage:batch_add'), {'name': 'Hack', 'start_date': '2026-06-01', 'seats': '10', 'courses': [str(self.course_a.id)]}),
            (reverse('manage:batch_edit', args=[batch.id]), {'name': 'Hacked', 'start_date': '2026-06-01', 'seats': '15', 'courses': [str(self.course_a.id)]}),
            (reverse('manage:batch_delete', args=[batch.id]), {}),
            (reverse('manage:batch_toggle_active', args=[batch.id]), {'action': 'deactivate'}),
        ]:
            resp = self.client.post(url, data)
            self.assertRedirects(resp, reverse('dashboard'), fetch_redirect_response=False)

        batch.refresh_from_db()
        self.assertEqual(batch.name, 'Keep Me')
        self.assertTrue(batch.is_active)

    def test_add_batch_and_validation(self):
        self.client.force_login(self.superuser)

        # Missing courses rejected
        resp = self.client.post(reverse('manage:batch_add'), {
            'name': 'No Course Batch',
            'start_date': '2026-06-01',
            'seats': '25',
            'is_active': 'on',
        })
        self.assertRedirects(resp, reverse('manage:batches'))
        self.assertFalse(Batch.objects.filter(name='No Course Batch').exists())

        # Invalid seats (0, negative, decimal) rejected
        for bad_seats in ['0', '-5', '12.5', 'abc', '']:
            self.client.post(reverse('manage:batch_add'), {
                'name': 'Bad Seat Batch',
                'start_date': '2026-06-01',
                'seats': bad_seats,
                'courses': [str(self.course_a.id)],
            })
            self.assertFalse(Batch.objects.filter(name='Bad Seat Batch').exists())

        # Valid create with multiple courses and optional teacher
        resp = self.client.post(reverse('manage:batch_add'), {
            'name': 'Morning Alpha',
            'start_date': '2026-06-15',
            'seats': '30',
            'is_active': 'on',
            'courses': [str(self.course_a.id), str(self.course_b.id)],
            'teachers': [str(self.teacher.id)],
        })
        self.assertRedirects(resp, reverse('manage:batches'))

        batch = Batch.objects.get(name='Morning Alpha')
        self.assertEqual(batch.seat, 30)
        self.assertTrue(batch.is_active)
        self.assertEqual(batch.start_date.strftime('%Y-%m-%d'), '2026-06-15')
        self.assertEqual(
            set(batch.course_set.values_list('id', flat=True)),
            {self.course_a.id, self.course_b.id},
        )
        self.assertEqual(list(batch.assign_teacher.values_list('id', flat=True)), [self.teacher.id])

    def test_edit_batch_and_seat_validation_below_enrolled(self):
        batch = Batch.objects.create(name='Edit Target', start_date=timezone.now(), seat=10, is_active=True)
        self.course_a.batch.add(batch)

        s1 = AuthUser.objects.create_user(email='e1@example.com', password=PASSWORD, name='E1')
        s2 = AuthUser.objects.create_user(email='e2@example.com', password=PASSWORD, name='E2')
        Enrollment.objects.create(student=s1, course=self.course_a, batch=batch, status=Enrollment.Status.APPROVED)
        Enrollment.objects.create(student=s2, course=self.course_a, batch=batch, status=Enrollment.Status.APPROVED)

        self.client.force_login(self.superuser)

        # Cannot set seats below current enrolled count (2)
        resp = self.client.post(
            reverse('manage:batch_edit', args=[batch.id]),
            {
                'name': 'Edit Target',
                'start_date': '2026-07-01',
                'seats': '1',
                'is_active': 'on',
                'courses': [str(self.course_a.id)],
            },
            follow=True,
        )
        self.assertContains(resp, 'below the current enrolled count (2)')
        batch.refresh_from_db()
        self.assertEqual(batch.seat, 10)

        # Setting seats equal to enrolled count (2) succeeds and updates courses/teachers
        resp = self.client.post(
            reverse('manage:batch_edit', args=[batch.id]),
            {
                'name': 'Edited Batch',
                'start_date': '2026-07-01',
                'seats': '2',
                'is_active': 'on',
                'courses': [str(self.course_b.id)],
                'teachers': [str(self.teacher.id)],
            },
        )
        self.assertRedirects(resp, reverse('manage:batches'))
        batch.refresh_from_db()
        self.assertEqual(batch.name, 'Edited Batch')
        self.assertEqual(batch.seat, 2)
        self.assertEqual(list(batch.course_set.values_list('id', flat=True)), [self.course_b.id])
        self.assertEqual(list(batch.assign_teacher.values_list('id', flat=True)), [self.teacher.id])

    def test_delete_empty_batch_succeeds_even_with_course_and_teacher_links(self):
        batch = Batch.objects.create(name='Empty Batch', start_date=timezone.now(), seat=15, is_active=True)
        self.course_a.batch.add(batch)
        batch.assign_teacher.add(self.teacher)

        self.client.force_login(self.superuser)
        resp = self.client.post(reverse('manage:batch_delete', args=[batch.id]))
        self.assertRedirects(resp, reverse('manage:batches'))
        self.assertFalse(Batch.objects.filter(id=batch.id).exists())
        self.assertTrue(Course.objects.filter(id=self.course_a.id).exists())
        self.assertTrue(Teacher.objects.filter(id=self.teacher.id).exists())

    def test_linked_batch_is_kept_and_can_be_deactivated_and_reactivated(self):
        self.client.force_login(self.superuser)

        # 1. Pending/rejected enrollment link keeps batch
        b_enr = Batch.objects.create(name='Enr Batch', start_date=timezone.now(), seat=15, is_active=True)
        Enrollment.objects.create(student=self.student, course=self.course_a, batch=b_enr, status=Enrollment.Status.PENDING)
        resp = self.client.post(reverse('manage:batch_delete', args=[b_enr.id]), follow=True)
        self.assertContains(resp, 'Cannot delete')
        self.assertContains(resp, '1 enrollment(s)')
        self.assertTrue(Batch.objects.filter(id=b_enr.id).exists())

        # 2. Task link keeps batch
        b_task = Batch.objects.create(name='Task Batch', start_date=timezone.now(), seat=15, is_active=True)
        Task.objects.create(
            assign_teacher=self.teacher, title='HW', subject=self.subject, batch=b_task,
            dateline=timezone.now() + timezone.timedelta(days=1), description='d',
        )
        self.client.post(reverse('manage:batch_delete', args=[b_task.id]))
        self.assertTrue(Batch.objects.filter(id=b_task.id).exists())

        # 3. Resource link keeps batch
        b_res = Batch.objects.create(name='Res Batch', start_date=timezone.now(), seat=15, is_active=True)
        Resource.objects.create(
            title='Notes', resource_type='documentation', teacher=self.teacher_user, batch=b_res,
        )
        self.client.post(reverse('manage:batch_delete', args=[b_res.id]))
        self.assertTrue(Batch.objects.filter(id=b_res.id).exists())

        # 4. BatchSubject link keeps batch
        b_sub = Batch.objects.create(name='Sub Batch', start_date=timezone.now(), seat=15, is_active=True)
        BatchSubject.objects.create(batch=b_sub, subject=self.subject, teacher=self.teacher)
        self.client.post(reverse('manage:batch_delete', args=[b_sub.id]))
        self.assertTrue(Batch.objects.filter(id=b_sub.id).exists())

        # 5. AuthUser.batch link keeps batch
        b_stu = Batch.objects.create(name='Stu Link Batch', start_date=timezone.now(), seat=15, is_active=True)
        self.student.batch = b_stu
        self.student.save(update_fields=['batch'])
        self.client.post(reverse('manage:batch_delete', args=[b_stu.id]))
        self.assertTrue(Batch.objects.filter(id=b_stu.id).exists())

        # Deactivate moves it to Inactive tab, Reactivate brings it back
        deact_resp = self.client.post(
            reverse('manage:batch_toggle_active', args=[b_enr.id]),
            {'action': 'deactivate'},
            follow=True,
        )
        self.assertContains(deact_resp, 'deactivated')
        b_enr.refresh_from_db()
        self.assertFalse(b_enr.is_active)

        active_page = self.client.get(reverse('manage:batches') + '?tab=active')
        self.assertNotIn(b_enr.id, [r['batch'].id for r in active_page.context['batch_rows']])
        inactive_page = self.client.get(reverse('manage:batches') + '?tab=inactive')
        self.assertIn(b_enr.id, [r['batch'].id for r in inactive_page.context['batch_rows']])

        react_resp = self.client.post(
            reverse('manage:batch_toggle_active', args=[b_enr.id]),
            {'action': 'reactivate'},
            follow=True,
        )
        self.assertContains(react_resp, 'reactivated')
        b_enr.refresh_from_db()
        self.assertTrue(b_enr.is_active)

    def test_inactive_batch_rejects_enrollment_in_public_enroll_and_approval(self):
        inactive_batch = Batch.objects.create(
            name='Closed Batch', start_date=timezone.now(), seat=20, is_active=False,
        )
        self.course_a.batch.add(inactive_batch)

        # Public/student enroll blocked when course has only inactive batches
        self.client.force_login(self.student)
        resp = self.client.post(reverse('student:enroll_course', args=[self.course_a.slug]), follow=True)
        self.assertContains(resp, 'no active batches')
        self.assertFalse(Enrollment.objects.filter(student=self.student, course=self.course_a).exists())

        # Even if course also has an active batch, explicitly submitting an inactive batch_id is rejected
        active_batch = Batch.objects.create(
            name='Open Batch', start_date=timezone.now(), seat=20, is_active=True,
        )
        self.course_a.batch.add(active_batch)
        resp = self.client.post(
            reverse('student:enroll_course', args=[self.course_a.slug]),
            {'batch_id': str(inactive_batch.id)},
            follow=True,
        )
        self.assertContains(resp, 'inactive')
        self.assertFalse(Enrollment.objects.filter(student=self.student, course=self.course_a).exists())

        # Admin approval rejects inactive batch and pending dropdown omits it
        pending = Enrollment.objects.create(
            student=self.student, course=self.course_a, status=Enrollment.Status.PENDING,
        )
        self.client.force_login(self.superuser)
        enrollments_page = self.client.get(reverse('manage:enrollments'))
        self.assertNotContains(enrollments_page, 'Closed Batch')
        self.assertContains(enrollments_page, 'Open Batch')

        approve_resp = self.client.post(
            reverse('manage:enrollment_approve', args=[pending.id]),
            {'batch_id': str(inactive_batch.id)},
            follow=True,
        )
        self.assertContains(approve_resp, 'inactive')
        pending.refresh_from_db()
        self.assertEqual(pending.status, Enrollment.Status.PENDING)
        self.assertIsNone(pending.batch)


class AdminTeacherLifecycleTests(TestCase):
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
        self.batch_a = Batch.objects.create(name='Batch Alpha', start_date=timezone.now(), seat=20, is_active=True)
        self.batch_b = Batch.objects.create(name='Batch Beta', start_date=timezone.now(), seat=20, is_active=True)
        self.batch_inactive = Batch.objects.create(name='Batch Dormant', start_date=timezone.now(), seat=20, is_active=False)
        self.subject = Subject.objects.create(name='Physics', is_active=True, create_by=self.superuser)

        self.clean_user = AuthUser.objects.create_user(
            email='clean.teacher@example.com',
            password=PASSWORD,
            name='Clean Teacher',
        )
        self.clean_teacher = Teacher.objects.create(user=self.clean_user, designation='Junior Lecturer')
        self.batch_a.assign_teacher.add(self.clean_teacher)

        self.history_user = AuthUser.objects.create_user(
            email='history.teacher@example.com',
            password=PASSWORD,
            name='History Teacher',
        )
        self.history_teacher = Teacher.objects.create(user=self.history_user, designation='Senior Lecturer')
        self.batch_a.assign_teacher.add(self.history_teacher)
        self.batch_b.assign_teacher.add(self.history_teacher)
        BatchSubject.objects.create(batch=self.batch_a, subject=self.subject, teacher=self.history_teacher)
        self.task = Task.objects.create(
            assign_teacher=self.history_teacher,
            title='Midterm Quiz',
            subject=self.subject,
            batch=self.batch_a,
            dateline=timezone.now() + timezone.timedelta(days=2),
            description='Quiz',
        )
        self.result = Result.objects.create(
            student=self.student,
            task=self.task,
            marks=85,
            assign_teacher=self.history_teacher,
        )
        self.pub_post = BlogPost.objects.create(
            author=self.history_teacher,
            title='Published Post',
            content='Body',
            status=BlogPost.Status.PUBLISHED,
        )
        self.draft_post = BlogPost.objects.create(
            author=self.history_teacher,
            title='Draft Post',
            content='Secret',
            status=BlogPost.Status.DRAFT,
        )

    def test_remove_teacher_without_history_deletes_only_teacher_profile(self):
        self.client.force_login(self.student)
        blocked = self.client.post(reverse('manage:teacher_remove', args=[self.clean_teacher.id]))
        self.assertRedirects(blocked, reverse('dashboard'), fetch_redirect_response=False)
        self.assertTrue(Teacher.objects.filter(id=self.clean_teacher.id).exists())

        self.client.force_login(self.superuser)
        resp = self.client.post(reverse('manage:teacher_remove', args=[self.clean_teacher.id]), follow=True)
        self.assertContains(resp, 'user account was kept')
        self.assertFalse(Teacher.objects.filter(id=self.clean_teacher.id).exists())
        self.assertTrue(AuthUser.objects.filter(id=self.clean_user.id).exists())

    def test_remove_teacher_with_history_deactivates_unassigns_and_blocks_access(self):
        self.client.force_login(self.superuser)
        resp = self.client.post(reverse('manage:teacher_remove', args=[self.history_teacher.id]), follow=True)
        self.assertContains(resp, 'Deactivated History Teacher')

        self.history_teacher.refresh_from_db()
        self.assertFalse(self.history_teacher.is_active)
        self.assertEqual(self.history_teacher.batches.count(), 0)

        # History records remain intact
        self.assertTrue(Task.objects.filter(id=self.task.id).exists())
        self.assertTrue(Result.objects.filter(id=self.result.id).exists())
        self.assertTrue(BlogPost.objects.filter(id=self.pub_post.id).exists())
        self.assertTrue(BatchSubject.objects.filter(teacher=self.history_teacher).exists())

        # Excluded from dashboard active teacher count and batch assign list
        dash = self.client.get(reverse('manage:dashboard'))
        self.assertEqual(dash.context['total_teachers'], 1)  # only clean_teacher
        batches_page = self.client.get(reverse('manage:batches'))
        self.assertNotIn(self.history_teacher.id, [t.id for t in batches_page.context['teachers']])

        # Inactive teacher cannot be assigned to a batch
        ajax = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        toggle_resp = self.client.post(
            reverse('manage:teacher_toggle_batch', args=[self.history_teacher.id, self.batch_a.id]),
            {'action': 'assign'},
            **ajax,
        )
        self.assertEqual(toggle_resp.status_code, 400)
        self.assertFalse(self.batch_a.assign_teacher.filter(id=self.history_teacher.id).exists())

        # Inactive teacher appears in Inactive tab, not Active tab
        active_tab = self.client.get(reverse('manage:teachers') + '?tab=active')
        self.assertNotIn(self.history_teacher.id, [c['teacher'].id for c in active_tab.context['teacher_cards']])
        inactive_tab = self.client.get(reverse('manage:teachers') + '?tab=inactive')
        self.assertIn(self.history_teacher.id, [c['teacher'].id for c in inactive_tab.context['teacher_cards']])

        # Inactive teacher cannot access teacher pages or teacher API actions
        self.client.force_login(self.history_user)
        self.assertFalse(self.history_user.is_teacher)
        self.assertRedirects(
            self.client.get(reverse('teacher:dashboard')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.get(reverse('teacher:blog_create')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        self.assertEqual(
            self.client.post(reverse('blogpost-list'), {'title': 'Blocked', 'content': 'x'}).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(reverse('blogpost-detail', args=[self.pub_post.id]), {'title': 'Tamper'}, content_type='application/json').status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse('blogpost-detail', args=[self.draft_post.id])).status_code,
            404,
        )

    def test_restore_teacher_via_restore_button_and_add_teacher_form(self):
        self.history_teacher.is_active = False
        self.history_teacher.save(update_fields=['is_active'])
        self.history_teacher.batches.clear()

        # Restore via dedicated Restore button
        self.client.force_login(self.superuser)
        resp = self.client.post(reverse('manage:teacher_restore', args=[self.history_teacher.id]), follow=True)
        self.assertContains(resp, 'Restored History Teacher')
        self.history_teacher.refresh_from_db()
        self.assertTrue(self.history_teacher.is_active)

        # Deactivate again and restore by adding the removed teacher again
        self.client.post(reverse('manage:teacher_remove', args=[self.history_teacher.id]))
        self.history_teacher.refresh_from_db()
        self.assertFalse(self.history_teacher.is_active)

        resp = self.client.post(reverse('manage:teacher_add'), {
            'mode': 'existing',
            'existing_user_id': str(self.history_user.id),
            'designation': 'Principal Lecturer',
            'batches': [str(self.batch_b.id)],
        }, follow=True)
        self.assertContains(resp, 'restored')
        self.history_teacher.refresh_from_db()
        self.assertTrue(self.history_teacher.is_active)
        self.assertEqual(self.history_teacher.designation, 'Principal Lecturer')
        self.assertEqual(list(self.history_teacher.batches.values_list('id', flat=True)), [self.batch_b.id])

        # Restored teacher regains teacher page access
        self.client.force_login(self.history_user)
        self.assertEqual(self.client.get(reverse('teacher:dashboard')).status_code, 200)

    def test_new_teacher_has_only_chosen_batches_and_counts_use_active_batches_only(self):
        self.client.force_login(self.superuser)

        # New teacher without batches selected has 0 batches
        self.client.post(reverse('manage:teacher_add'), {
            'mode': 'new',
            'name': 'Zero Batch Teacher',
            'email': 'zerobatch@example.com',
            'password': PASSWORD,
            'designation': 'Lecturer',
        })
        t_zero = Teacher.objects.get(user__email='zerobatch@example.com')
        self.assertEqual(t_zero.batches.count(), 0)

        # New teacher with specific batches (inactive batch must be ignored)
        self.client.post(reverse('manage:teacher_add'), {
            'mode': 'new',
            'name': 'Chosen Batch Teacher',
            'email': 'chosen@example.com',
            'password': PASSWORD,
            'designation': 'Lecturer',
            'batches': [str(self.batch_b.id), str(self.batch_inactive.id)],
        })
        t_chosen = Teacher.objects.get(user__email='chosen@example.com')
        self.assertEqual(list(t_chosen.batches.values_list('id', flat=True)), [self.batch_b.id])

        # Page displays active batch counts cleanly and omits inactive batches
        page = self.client.get(reverse('manage:teachers'))
        self.assertEqual(page.context['total_active_batches'], 2)
        self.assertEqual(page.context['unassigned_batches_count'], 0)
        self.assertContains(page, '0 of 2 batches assigned')
        self.assertContains(page, '+ Assign batch (2 available)')
        self.assertContains(page, '1 of 2 batches assigned')
        self.assertContains(page, '+ Assign batch (1 available)')
        self.assertNotContains(page, 'Batch Dormant')


class AdminFooterTests(TestCase):
    def setUp(self):
        self.superuser = AuthUser.objects.create_superuser(
            email='admin@example.com',
            password=PASSWORD,
            name='Portal Admin',
        )
        self.batch = Batch.objects.create(
            name='Footer Batch',
            start_date=timezone.now(),
            seat=10,
            is_active=True,
        )

    def test_admin_footer_renders_on_all_manage_pages(self):
        self.client.force_login(self.superuser)
        year = timezone.now().year
        urls = [
            reverse('manage:dashboard'),
            reverse('manage:batches'),
            reverse('manage:batch_detail', args=[self.batch.id]),
            reverse('manage:enrollments'),
            reverse('manage:students'),
            reverse('manage:teachers'),
            reverse('manage:courses'),
            reverse('manage:payments'),
        ]
        for url in urls:
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, f'{year} SUN-DIAL Coaching Center')
                self.assertContains(resp, 'Admin Panel')
                self.assertContains(resp, 'Public Home')


class AdminInvoicesTests(TestCase):
    def setUp(self):
        self.superuser = AuthUser.objects.create_superuser(
            email='admin@example.com',
            password=PASSWORD,
            name='Portal Admin',
        )
        self.batch = Batch.objects.create(
            name='Billing Batch',
            start_date=timezone.now(),
            seat=30,
            is_active=True,
        )
        self.course_paid = Course.objects.create(
            name='Physics HSC', seats=30, short_description='Physics', price=2500, is_published=True,
        )
        self.course_free = Course.objects.create(
            name='Orientation Seminar', seats=30, short_description='Free', price=0, is_published=True,
        )
        self.course_paid.batch.add(self.batch)
        self.course_free.batch.add(self.batch)

        self.stu_active = AuthUser.objects.create_user(
            email='active.stu@example.com', password=PASSWORD, name='Active Student', phone='01711111111',
        )
        self.stu_pending = AuthUser.objects.create_user(
            email='pending.stu@example.com', password=PASSWORD, name='Pending Student',
        )
        self.stu_inactive = AuthUser.objects.create_user(
            email='inactive.stu@example.com', password=PASSWORD, name='Inactive Student', is_active=False,
        )

        self.enr_active = Enrollment.objects.create(
            student=self.stu_active,
            course=self.course_paid,
            batch=self.batch,
            status=Enrollment.Status.APPROVED,
            approved_at=timezone.now(),
        )
        self.enr_free = Enrollment.objects.create(
            student=self.stu_active,
            course=self.course_free,
            batch=self.batch,
            status=Enrollment.Status.APPROVED,
            approved_at=timezone.now(),
        )
        Enrollment.objects.create(
            student=self.stu_pending,
            course=self.course_paid,
            batch=self.batch,
            status=Enrollment.Status.PENDING,
        )
        Enrollment.objects.create(
            student=self.stu_inactive,
            course=self.course_paid,
            batch=self.batch,
            status=Enrollment.Status.APPROVED,
            approved_at=timezone.now(),
        )

    def test_non_superuser_blocked_from_payments_and_generation(self):
        self.client.force_login(self.stu_active)
        self.assertRedirects(
            self.client.get(reverse('manage:payments')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )
        resp = self.client.post(reverse('manage:generate_invoices'))
        self.assertRedirects(resp, reverse('dashboard'), fetch_redirect_response=False)
        self.assertEqual(Invoice.objects.count(), 0)

        self.client.force_login(self.superuser)
        self.assertEqual(self.client.get(reverse('manage:generate_invoices')).status_code, 405)

    def test_generate_monthly_invoices_idempotent_and_snapshots_course_price(self):
        self.client.force_login(self.superuser)
        this_month = current_dhaka_month()

        resp = self.client.post(reverse('manage:generate_invoices'), follow=True)
        self.assertContains(resp, 'Generated 2 invoice(s)')
        self.assertEqual(Invoice.objects.count(), 2)

        inv_paid = Invoice.objects.get(enrollment=self.enr_active, billing_month=this_month)
        self.assertEqual(inv_paid.amount, 2500)
        self.assertEqual(inv_paid.paid_amount, 0)
        self.assertEqual(inv_paid.due_amount, 2500)
        self.assertEqual(inv_paid.status, Invoice.Status.UNPAID)
        self.assertEqual(inv_paid.batch, self.batch)

        inv_free = Invoice.objects.get(enrollment=self.enr_free, billing_month=this_month)
        self.assertEqual(inv_free.amount, 0)
        self.assertEqual(inv_free.status, Invoice.Status.PAID)

        # Updating course price does not alter existing invoice, and re-running is idempotent
        self.course_paid.price = 3000
        self.course_paid.save(update_fields=['price'])

        resp2 = self.client.post(reverse('manage:generate_invoices'), follow=True)
        self.assertContains(resp2, 'No new invoices generated')
        self.assertEqual(Invoice.objects.count(), 2)
        inv_paid.refresh_from_db()
        self.assertEqual(inv_paid.amount, 2500)

        # Approving another student later and generating again creates only the missing invoice
        new_stu = AuthUser.objects.create_user(email='late@example.com', password=PASSWORD, name='Late Joiner')
        Enrollment.objects.create(
            student=new_stu, course=self.course_paid, batch=self.batch,
            status=Enrollment.Status.APPROVED, approved_at=timezone.now(),
        )
        res = generate_monthly_invoices(month=this_month)
        self.assertEqual(res['created'], 1)
        self.assertEqual(res['skipped'], 2)
        self.assertEqual(Invoice.objects.count(), 3)

        # Generating for a month prior to approved_at skips enrollments approved later
        prev_month = shift_month(this_month, -1)
        prev_res = generate_monthly_invoices(month=prev_month)
        self.assertEqual(prev_res['created'], 0)

    def test_payments_page_lists_and_filters_invoices(self):
        self.client.force_login(self.superuser)
        self.client.post(reverse('manage:generate_invoices'))

        page = self.client.get(reverse('manage:payments'))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Generate this month's invoices")
        self.assertContains(page, 'Active Student')
        self.assertContains(page, 'Physics HSC')
        self.assertEqual(page.context['total_billed'], 2500)
        self.assertEqual(page.context['total_paid'], 0)
        self.assertEqual(page.context['total_due'], 2500)

        unpaid_page = self.client.get(reverse('manage:payments') + '?status=unpaid')
        self.assertEqual(unpaid_page.context['page_obj'].paginator.count, 1)
        paid_page = self.client.get(reverse('manage:payments') + '?status=paid')
        self.assertEqual(paid_page.context['page_obj'].paginator.count, 1)

        month_str = current_dhaka_month().strftime('%Y-%m')
        month_page = self.client.get(reverse('manage:payments') + f'?month={month_str}&q=Physics')
        self.assertEqual(month_page.context['page_obj'].paginator.count, 1)
