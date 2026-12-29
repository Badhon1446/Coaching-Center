import datetime
import json
import re
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.views.decorators.http import require_POST

from eduapp.models import AuthUser, Batch, BatchSubject, BlogPost, Course, Enrollment, Invoice, Result, Task, Teacher
from eduapp.services.billing import (
    approve_enrollment,
    compute_seat_info,
    current_dhaka_month,
    generate_monthly_invoices,
    get_admissions_last_12_months,
    get_batch_dependencies,
    get_batch_enrolled_count,
    get_batch_free_seats_map,
    get_batch_summaries,
    get_seats_chart_data,
    get_teacher_history_counts,
    reject_enrollment,
    total_approved_students_count,
)
from eduapp.views.decorators import admin_required


def _parse_non_negative_int(raw_value):
    text = str(raw_value if raw_value is not None else '').strip()
    if not re.fullmatch(r'\d+', text):
        return None
    return int(text)


def _parse_positive_int(raw_value):
    value = _parse_non_negative_int(raw_value)
    if value is None or value <= 0:
        return None
    return value


def _parse_batch_start_date(raw_value):
    text = str(raw_value if raw_value is not None else '').strip()
    if not text:
        return None
    dt = parse_datetime(text)
    if dt is not None:
        return timezone.make_aware(dt) if timezone.is_naive(dt) else dt
    d = parse_date(text)
    if d is not None:
        return timezone.make_aware(datetime.datetime.combine(d, datetime.time(0, 0)))
    return None


def _batches_redirect(tab=None):
    url = reverse('manage:batches')
    if tab == 'inactive':
        return redirect(f'{url}?tab=inactive')
    return redirect(url)


def _validate_batch_payload(request):
    name = (request.POST.get('name') or '').strip()
    if not name:
        return None, 'Batch name is required.'
    if len(name) > 150:
        return None, 'Batch name must be at most 150 characters.'

    start_date = _parse_batch_start_date(request.POST.get('start_date'))
    if start_date is None:
        return None, 'Please enter a valid start date.'

    raw_seats = request.POST.get('seats')
    if raw_seats is None:
        raw_seats = request.POST.get('seat')
    seat = _parse_positive_int(raw_seats)
    if seat is None:
        return None, 'Seats must be a whole number greater than 0.'

    is_active = request.POST.get('is_active') in ('on', 'true', '1', 'yes')

    course_ids = [int(cid) for cid in request.POST.getlist('courses') if str(cid).isdigit()]
    courses = list(Course.objects.filter(id__in=course_ids))
    if not courses:
        return None, 'Select at least one course for the batch.'

    teacher_ids = [int(tid) for tid in request.POST.getlist('teachers') if str(tid).isdigit()]
    teachers = list(Teacher.objects.filter(id__in=teacher_ids, is_active=True))

    return {
        'name': name,
        'start_date': start_date,
        'seat': seat,
        'is_active': is_active,
        'courses': courses,
        'teachers': teachers,
    }, None


def _is_ajax(request):
    return (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in (request.headers.get('Accept') or '')
    )


@admin_required
def admin_dashboard(request):
    total_students = total_approved_students_count()
    total_teachers = Teacher.objects.filter(is_active=True).count()
    active_batches = Batch.objects.filter(is_active=True).count()
    pending_enrollments = Enrollment.objects.filter(status=Enrollment.Status.PENDING).count()

    return render(request, 'admin_portal/dashboard.html', {
        'total_students': total_students,
        'total_teachers': total_teachers,
        'active_batches': active_batches,
        'pending_enrollments': pending_enrollments,
        'seats_chart_data': get_seats_chart_data(),
        'admissions_chart_data': get_admissions_last_12_months(),
    })


@admin_required
def batches_list(request):
    tab = (request.GET.get('tab') or 'active').strip().lower()
    if tab not in ('active', 'inactive'):
        tab = 'active'

    all_rows = get_batch_summaries()
    active_rows = [row for row in all_rows if row['batch'].is_active]
    inactive_rows = [row for row in all_rows if not row['batch'].is_active]
    batch_rows = active_rows if tab == 'active' else inactive_rows

    full_count = sum(1 for row in active_rows if row['is_full'])
    nearly_full_count = sum(1 for row in active_rows if row['is_nearly_full'])

    courses = Course.objects.order_by('name', 'id')
    teachers = Teacher.objects.filter(is_active=True).select_related('user').order_by('user__name', 'id')

    return render(request, 'admin_portal/batches.html', {
        'tab': tab,
        'batch_rows': batch_rows,
        'active_count': len(active_rows),
        'inactive_count': len(inactive_rows),
        'full_count': full_count,
        'nearly_full_count': nearly_full_count,
        'courses': courses,
        'teachers': teachers,
    })


@admin_required
@require_POST
def batch_add(request):
    payload, error = _validate_batch_payload(request)
    if error:
        messages.error(request, error)
        return _batches_redirect(request.POST.get('tab'))

    with transaction.atomic():
        batch = Batch.objects.create(
            name=payload['name'],
            start_date=payload['start_date'],
            seat=payload['seat'],
            is_active=payload['is_active'],
        )
        batch.course_set.set(payload['courses'])
        if payload['teachers']:
            batch.assign_teacher.set(payload['teachers'])

    messages.success(request, f'Created batch "{batch.name}".')
    return _batches_redirect('active' if batch.is_active else 'inactive')


@admin_required
@require_POST
def batch_edit(request, batch_id):
    tab = (request.POST.get('tab') or '').strip().lower()
    payload, error = _validate_batch_payload(request)
    if error:
        messages.error(request, error)
        return _batches_redirect(tab)

    with transaction.atomic():
        batch = get_object_or_404(Batch.objects.select_for_update(), id=batch_id)
        enrolled_count = get_batch_enrolled_count(batch)
        if payload['seat'] < enrolled_count:
            messages.error(
                request,
                f'Seats cannot be set below the current enrolled count ({enrolled_count}).',
            )
            return _batches_redirect(tab)

        batch.name = payload['name']
        batch.start_date = payload['start_date']
        batch.seat = payload['seat']
        batch.is_active = payload['is_active']
        batch.save(update_fields=['name', 'start_date', 'seat', 'is_active'])
        batch.course_set.set(payload['courses'])
        batch.assign_teacher.set(payload['teachers'])

    messages.success(request, f'Updated batch "{batch.name}".')
    return _batches_redirect('active' if batch.is_active else 'inactive')


@admin_required
@require_POST
def batch_delete(request, batch_id):
    tab = (request.POST.get('tab') or '').strip().lower()
    with transaction.atomic():
        batch = get_object_or_404(Batch.objects.select_for_update(), id=batch_id)
        deps = get_batch_dependencies(batch)
        if any(deps.values()):
            parts = []
            if deps['enrollments']:
                parts.append(f"{deps['enrollments']} enrollment(s)")
            if deps['tasks']:
                parts.append(f"{deps['tasks']} task(s)")
            if deps['resources']:
                parts.append(f"{deps['resources']} resource(s)")
            if deps['subjects']:
                parts.append(f"{deps['subjects']} subject assignment(s)")
            if deps['students']:
                parts.append(f"{deps['students']} student link(s)")
            summary = ', '.join(parts)
            messages.error(
                request,
                f'Cannot delete "{batch.name}" because it has linked history ({summary}). Deactivate it instead.',
            )
            return _batches_redirect(tab or ('active' if batch.is_active else 'inactive'))

        batch_name = batch.name
        was_active = batch.is_active
        batch.delete()

    messages.success(request, f'Deleted batch "{batch_name}".')
    return _batches_redirect(tab or ('active' if was_active else 'inactive'))


@admin_required
@require_POST
def batch_toggle_active(request, batch_id):
    tab = (request.POST.get('tab') or '').strip().lower()
    batch = get_object_or_404(Batch, id=batch_id)
    requested_action = (request.POST.get('action') or '').strip().lower()
    if requested_action == 'deactivate':
        target = False
    elif requested_action in ('activate', 'reactivate'):
        target = True
    else:
        target = not batch.is_active

    batch.is_active = target
    batch.save(update_fields=['is_active'])
    state = 'reactivated' if batch.is_active else 'deactivated'
    messages.success(request, f'Batch "{batch.name}" has been {state}.')
    return _batches_redirect(tab or ('active' if batch.is_active else 'inactive'))


@admin_required
def batch_detail(request, batch_id):
    batch = get_object_or_404(
        Batch.objects.prefetch_related('course_set', 'assign_teacher__user'),
        id=batch_id,
    )
    approved_enrollments = (
        Enrollment.objects.filter(batch=batch, status=Enrollment.Status.APPROVED)
        .select_related('student', 'course')
        .order_by('student__name', 'course__name', 'id')
    )

    students_map = {}
    for enrollment in approved_enrollments:
        entry = students_map.setdefault(enrollment.student_id, {
            'student': enrollment.student,
            'courses': [],
        })
        entry['courses'].append(enrollment.course)

    student_rows = list(students_map.values())
    seat_info = compute_seat_info(batch.seat, len(student_rows))

    return render(request, 'admin_portal/batch_detail.html', {
        'batch': batch,
        'courses': list(batch.course_set.all()),
        'teachers': list(batch.assign_teacher.all()),
        'student_rows': student_rows,
        'seat_info': seat_info,
    })


@admin_required
def enrollments_list(request):
    tab = (request.GET.get('tab') or Enrollment.Status.PENDING).strip().lower()
    valid_tabs = {
        Enrollment.Status.PENDING,
        Enrollment.Status.APPROVED,
        Enrollment.Status.REJECTED,
    }
    if tab not in valid_tabs:
        tab = Enrollment.Status.PENDING

    status_counts = {
        row['status']: row['total']
        for row in Enrollment.objects.values('status').annotate(total=Count('id'))
    }

    enrollments = list(
        Enrollment.objects.filter(status=tab)
        .select_related('student', 'course', 'batch')
        .prefetch_related('course__batch')
        .order_by('-created_at', '-id')
    )

    rows = []
    if tab == Enrollment.Status.PENDING:
        free_seats_map = get_batch_free_seats_map()
        for enrollment in enrollments:
            course_batches = sorted(
                [b for b in enrollment.course.batch.all() if b.is_active],
                key=lambda b: (b.name, b.id),
            )
            batch_options = []
            selected_batch_id = None
            for batch in course_batches:
                free = free_seats_map.get(batch.id, batch.seat)
                batch_options.append({
                    'batch': batch,
                    'free': free,
                    'is_full': free <= 0,
                })
                if selected_batch_id is None and free > 0:
                    selected_batch_id = batch.id

            rows.append({
                'enrollment': enrollment,
                'batch_options': batch_options,
                'selected_batch_id': selected_batch_id,
                'all_full': bool(batch_options) and selected_batch_id is None,
            })
    else:
        for enrollment in enrollments:
            rows.append({'enrollment': enrollment})

    return render(request, 'admin_portal/enrollments.html', {
        'tab': tab,
        'rows': rows,
        'counts': {
            'pending': status_counts.get(Enrollment.Status.PENDING, 0),
            'approved': status_counts.get(Enrollment.Status.APPROVED, 0),
            'rejected': status_counts.get(Enrollment.Status.REJECTED, 0),
        },
    })


@admin_required
@require_POST
def enrollment_approve(request, enrollment_id):
    raw_batch_id = (request.POST.get('batch_id') or '').strip()
    batch_id = int(raw_batch_id) if raw_batch_id.isdigit() else None
    ok, msg = approve_enrollment(enrollment_id, batch_id)
    if ok:
        messages.success(request, msg)
    else:
        messages.error(request, msg)
    return redirect('manage:enrollments')


@admin_required
@require_POST
def enrollment_reject(request, enrollment_id):
    ok, msg = reject_enrollment(enrollment_id)
    if ok:
        messages.success(request, msg)
    else:
        messages.error(request, msg)
    return redirect('manage:enrollments')


@admin_required
def students_list(request):
    search_query = (request.GET.get('q') or '').strip()
    batch_raw = (request.GET.get('batch') or '').strip()
    batch_id = int(batch_raw) if batch_raw.isdigit() else None

    approved_enrollments_qs = (
        Enrollment.objects.filter(status=Enrollment.Status.APPROVED)
        .select_related('batch', 'course')
        .order_by('batch__name', 'course__name')
    )

    students = (
        AuthUser.objects.filter(teacher__isnull=True, is_superuser=False)
        .prefetch_related(
            Prefetch('enrollments', queryset=approved_enrollments_qs, to_attr='approved_enrollments')
        )
        .order_by('name', 'id')
    )

    if search_query:
        students = students.filter(
            Q(name__icontains=search_query)
            | Q(email__icontains=search_query)
            | Q(phone__icontains=search_query)
        )

    if batch_id is not None:
        students = students.filter(
            enrollments__status=Enrollment.Status.APPROVED,
            enrollments__batch_id=batch_id,
        ).distinct()

    paginator = Paginator(students, 25)
    page_obj = paginator.get_page(request.GET.get('page'))

    student_rows = []
    for student in page_obj:
        seen_batches = {}
        for enr in student.approved_enrollments:
            if enr.batch and enr.batch_id not in seen_batches:
                seen_batches[enr.batch_id] = enr.batch
        student_rows.append({
            'student': student,
            'batches': list(seen_batches.values()),
            'enrolled_count': len(student.approved_enrollments),
        })

    params = {}
    if search_query:
        params['q'] = search_query
    if batch_id is not None:
        params['batch'] = str(batch_id)

    batches = Batch.objects.order_by('name', 'id')

    return render(request, 'admin_portal/students.html', {
        'student_rows': student_rows,
        'page_obj': page_obj,
        'batches': batches,
        'search_query': search_query,
        'selected_batch_id': batch_id,
        'query_params': urlencode(params),
    })


@admin_required
@require_POST
def student_edit(request, user_id):
    student = get_object_or_404(AuthUser, id=user_id, teacher__isnull=True, is_superuser=False)
    name = (request.POST.get('name') or '').strip()
    phone = (request.POST.get('phone') or '').strip()
    address = (request.POST.get('address') or '').strip()

    if not name:
        messages.error(request, 'Student name is required.')
        return redirect('manage:students')
    if len(name) > 250:
        messages.error(request, 'Student name is too long (max 250 characters).')
        return redirect('manage:students')
    if len(phone) > 11:
        messages.error(request, 'Phone number must be at most 11 characters.')
        return redirect('manage:students')

    student.name = name
    student.phone = phone
    student.address = address
    student.save(update_fields=['name', 'phone', 'address'])
    messages.success(request, f'Updated {student.name}.')
    return redirect('manage:students')


@admin_required
@require_POST
def student_toggle_active(request, user_id):
    student = get_object_or_404(AuthUser, id=user_id, teacher__isnull=True, is_superuser=False)
    student.is_active = not student.is_active
    student.save(update_fields=['is_active'])
    state = 'activated' if student.is_active else 'deactivated'
    messages.success(request, f'{student.name} has been {state}.')
    return redirect('manage:students')


@admin_required
def courses_list(request):
    courses = Course.objects.prefetch_related('batch').order_by('name', 'id')
    batches = Batch.objects.order_by('name', 'id')
    return render(request, 'admin_portal/courses.html', {
        'courses': courses,
        'batches': batches,
    })


@admin_required
@require_POST
def course_update_fee(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    raw_price = request.POST.get('price')
    if raw_price is None and request.content_type == 'application/json':
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except (ValueError, UnicodeDecodeError):
            payload = {}
        raw_price = payload.get('price')

    price = _parse_non_negative_int(raw_price)
    if price is None:
        if _is_ajax(request):
            return JsonResponse({
                'ok': False,
                'error': 'Enter a whole number 0 or greater.',
                'old_price': course.price,
            }, status=400)
        messages.error(request, 'Fee must be a whole number 0 or greater.')
        return redirect('manage:courses')

    course.price = price
    course.save(update_fields=['price'])

    if _is_ajax(request):
        return JsonResponse({
            'ok': True,
            'price': course.price,
            'formatted_price': f'৳{course.price:,}',
            'message': 'Saved',
        })
    messages.success(request, f'Saved fee for {course.name}.')
    return redirect('manage:courses')


@admin_required
@require_POST
def course_toggle_published(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    course.is_published = not course.is_published
    course.save(update_fields=['is_published'])

    if _is_ajax(request):
        return JsonResponse({
            'ok': True,
            'is_published': course.is_published,
            'message': 'Saved',
        })
    state = 'published' if course.is_published else 'hidden'
    messages.success(request, f'{course.name} is now {state}.')
    return redirect('manage:courses')


@admin_required
@require_POST
def course_update(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    seats = _parse_non_negative_int(request.POST.get('seats'))
    if seats is None:
        messages.error(request, 'Seats must be a whole number 0 or greater.')
        return redirect('manage:courses')

    is_published = request.POST.get('is_published') in ('on', 'true', '1', 'yes')
    batch_ids = [b for b in request.POST.getlist('batches') if str(b).isdigit()]
    selected_batches = Batch.objects.filter(id__in=batch_ids)

    course.seats = seats
    course.is_published = is_published
    course.save(update_fields=['seats', 'is_published'])
    course.batch.set(selected_batches)

    messages.success(request, f'Updated {course.name}.')
    return redirect('manage:courses')


@admin_required
def teachers_list(request):
    tab = (request.GET.get('tab') or 'active').strip().lower()
    if tab not in ('active', 'inactive'):
        tab = 'active'

    all_teachers = list(
        Teacher.objects.select_related('user')
        .prefetch_related('batches')
        .order_by('user__name', 'id')
    )
    active_teachers = [t for t in all_teachers if t.is_active]
    inactive_teachers = [t for t in all_teachers if not t.is_active]
    shown_teachers = active_teachers if tab == 'active' else inactive_teachers

    active_batches = list(
        Batch.objects.filter(is_active=True)
        .annotate(
            enrolled_count=Count(
                'enrollments__student_id',
                filter=Q(enrollments__status=Enrollment.Status.APPROVED),
                distinct=True,
            ),
            teacher_count=Count(
                'assign_teacher',
                filter=Q(assign_teacher__is_active=True),
                distinct=True,
            ),
        )
        .order_by('name', 'id')
    )
    total_active_batches = len(active_batches)
    unassigned_batches_count = sum(1 for b in active_batches if b.teacher_count == 0)

    bs_counts = {
        (row['teacher_id'], row['batch_id']): row['total']
        for row in BatchSubject.objects.values('teacher_id', 'batch_id').annotate(total=Count('id'))
    }
    task_counts = {
        (row['assign_teacher_id'], row['batch_id']): row['total']
        for row in Task.objects.values('assign_teacher_id', 'batch_id').annotate(total=Count('id'))
    }
    bs_totals = {
        row['teacher_id']: row['total']
        for row in BatchSubject.objects.values('teacher_id').annotate(total=Count('id'))
    }
    task_totals = {
        row['assign_teacher_id']: row['total']
        for row in Task.objects.values('assign_teacher_id').annotate(total=Count('id'))
    }
    result_totals = {
        row['assign_teacher_id']: row['total']
        for row in Result.objects.values('assign_teacher_id').annotate(total=Count('id'))
    }
    post_totals = {
        row['author_id']: row['total']
        for row in BlogPost.objects.values('author_id').annotate(total=Count('id'))
    }

    teacher_cards = []
    for teacher in shown_teachers:
        assigned_ids = {b.id for b in teacher.batches.all()}
        assigned_batches = []
        available_batches = []
        for batch in active_batches:
            bs_count = bs_counts.get((teacher.id, batch.id), 0)
            task_count = task_counts.get((teacher.id, batch.id), 0)
            entry = {
                'batch': batch,
                'has_dependencies': (bs_count + task_count) > 0,
                'bs_count': bs_count,
                'task_count': task_count,
            }
            if batch.id in assigned_ids:
                assigned_batches.append(entry)
            else:
                available_batches.append(entry)

        history = {
            'batches': len(assigned_batches),
            'subjects': bs_totals.get(teacher.id, 0),
            'tasks': task_totals.get(teacher.id, 0),
            'results': result_totals.get(teacher.id, 0),
            'posts': post_totals.get(teacher.id, 0),
        }
        has_history = (history['subjects'] + history['tasks'] + history['results'] + history['posts']) > 0
        available_count = len(available_batches)

        teacher_cards.append({
            'teacher': teacher,
            'assigned_batches': assigned_batches,
            'available_batches': available_batches,
            'assigned_count': len(assigned_batches),
            'available_count': available_count,
            'history': history,
            'has_history': has_history,
        })

    batches_state = {}
    for b in active_batches:
        batches_state[str(b.id)] = {
            'id': b.id,
            'name': b.name,
            'enrolled': b.enrolled_count,
            'seat': b.seat,
            'teacherIds': [
                t.id for t in active_teachers if any(tb.id == b.id for tb in t.batches.all())
            ],
            'toggleUrlTemplate': reverse('manage:teacher_toggle_batch', args=[0, b.id]),
        }

    teacher_deps_state = {
        str(t.id): [
            b.id for b in active_batches
            if (bs_counts.get((t.id, b.id), 0) + task_counts.get((t.id, b.id), 0)) > 0
        ]
        for t in active_teachers
    }

    available_users = (
        AuthUser.objects.filter(Q(teacher__isnull=True) | Q(teacher__is_active=False))
        .select_related('teacher')
        .order_by('name', 'email')
    )

    return render(request, 'admin_portal/teachers.html', {
        'tab': tab,
        'teacher_cards': teacher_cards,
        'active_count': len(active_teachers),
        'inactive_count': len(inactive_teachers),
        'active_batches': active_batches,
        'total_active_batches': total_active_batches,
        'unassigned_batches_count': unassigned_batches_count,
        'available_users': available_users,
        'teachers_state': {
            'totalActiveBatches': total_active_batches,
            'batches': batches_state,
            'teacherDeps': teacher_deps_state,
        },
    })


@admin_required
@require_POST
def teacher_add(request):
    mode = (request.POST.get('mode') or 'existing').strip()
    designation = (request.POST.get('designation') or '').strip()

    if not designation:
        messages.error(request, 'Designation is required.')
        return redirect('manage:teachers')

    batch_ids = [int(bid) for bid in request.POST.getlist('batches') if str(bid).isdigit()]
    selected_batches = list(Batch.objects.filter(id__in=batch_ids, is_active=True))

    if mode == 'existing':
        user_id = (request.POST.get('existing_user_id') or '').strip()
        if not user_id.isdigit():
            messages.error(request, 'Please select a valid user.')
            return redirect('manage:teachers')

        user = AuthUser.objects.filter(id=int(user_id)).first()
        if user is None:
            messages.error(request, 'Selected user was not found.')
            return redirect('manage:teachers')

        existing_teacher = Teacher.objects.filter(user=user).first()
        if existing_teacher is not None:
            if existing_teacher.is_active:
                messages.error(request, f'{user.name} is already a teacher.')
                return redirect('manage:teachers')
            existing_teacher.is_active = True
            existing_teacher.designation = designation
            existing_teacher.save(update_fields=['is_active', 'designation'])
            existing_teacher.batches.set(selected_batches)
            messages.success(request, f'{user.name} restored as a teacher.')
            return redirect('manage:teachers')

        teacher = Teacher.objects.create(user=user, designation=designation, is_active=True)
        if selected_batches:
            teacher.batches.set(selected_batches)
        messages.success(request, f'{teacher.user.name} added as a teacher.')
        return redirect('manage:teachers')

    if mode == 'new':
        name = (request.POST.get('name') or '').strip()
        email = (request.POST.get('email') or '').strip().lower()
        phone = (request.POST.get('phone') or '').strip()
        password = request.POST.get('password') or ''

        if not name or not email or not password:
            messages.error(request, 'Name, email, and password are required for a new user.')
            return redirect('manage:teachers')

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, 'Please enter a valid email address.')
            return redirect('manage:teachers')

        if len(phone) > 11:
            messages.error(request, 'Phone number must be at most 11 characters.')
            return redirect('manage:teachers')

        if AuthUser.objects.filter(email__iexact=email).exists():
            messages.error(request, 'An account with this email already exists.')
            return redirect('manage:teachers')

        with transaction.atomic():
            user = AuthUser.objects.create_user(
                email=email,
                password=password,
                name=name,
                phone=phone,
            )
            teacher = Teacher.objects.create(user=user, designation=designation, is_active=True)
            if selected_batches:
                teacher.batches.set(selected_batches)

        messages.success(request, f'{teacher.user.name} created and added as a teacher.')
        return redirect('manage:teachers')

    messages.error(request, 'Invalid teacher creation mode.')
    return redirect('manage:teachers')


@admin_required
@require_POST
def teacher_remove(request, teacher_id):
    with transaction.atomic():
        teacher = get_object_or_404(
            Teacher.objects.select_for_update().select_related('user'),
            id=teacher_id,
        )
        counts = get_teacher_history_counts(teacher)
        has_history = (
            counts['subjects'] + counts['tasks'] + counts['results'] + counts['posts']
        ) > 0
        teacher_name = teacher.user.name

        if not has_history:
            teacher.delete()
            messages.success(
                request,
                f'Removed teacher profile for {teacher_name}. Their user account was kept.',
            )
        else:
            teacher.is_active = False
            teacher.save(update_fields=['is_active'])
            teacher.batches.clear()
            messages.success(
                request,
                f'Deactivated {teacher_name} and unassigned from all batches. Teaching history was kept.',
            )
    return redirect('manage:teachers')


@admin_required
@require_POST
def teacher_restore(request, teacher_id):
    teacher = get_object_or_404(Teacher.objects.select_related('user'), id=teacher_id)
    teacher.is_active = True
    teacher.save(update_fields=['is_active'])
    messages.success(request, f'Restored {teacher.user.name} as an active teacher.')
    return redirect('manage:teachers')


@admin_required
@require_POST
def teacher_toggle_batch(request, teacher_id, batch_id):
    teacher = get_object_or_404(Teacher.objects.select_related('user'), id=teacher_id)
    batch = get_object_or_404(Batch, id=batch_id)

    if not teacher.is_active:
        msg = 'Inactive teachers cannot be assigned to batches.'
        if _is_ajax(request):
            return JsonResponse({'ok': False, 'message': msg}, status=400)
        messages.error(request, msg)
        return redirect('manage:teachers')

    currently_assigned = batch.assign_teacher.filter(id=teacher.id).exists()
    requested_action = (request.POST.get('action') or '').strip().lower()

    if requested_action == 'assign':
        target_assigned = True
    elif requested_action == 'remove':
        target_assigned = False
    else:
        target_assigned = not currently_assigned

    if target_assigned and not batch.is_active:
        msg = f'{batch.name} is inactive and cannot be assigned.'
        if _is_ajax(request):
            return JsonResponse({'ok': False, 'message': msg}, status=400)
        messages.error(request, msg)
        return redirect('manage:teachers')

    if not target_assigned and currently_assigned:
        bs_count = BatchSubject.objects.filter(teacher=teacher, batch=batch).count()
        task_count = Task.objects.filter(assign_teacher=teacher, batch=batch).count()
        confirmed = request.POST.get('confirmed') in ('1', 'true', 'yes')
        if (bs_count + task_count) > 0 and not confirmed:
            msg = (
                f'{teacher.user.name} has {bs_count} subject assignment(s) and '
                f'{task_count} task(s) in {batch.name}. Remove from batch anyway?'
            )
            if _is_ajax(request):
                return JsonResponse({
                    'ok': False,
                    'needs_confirm': True,
                    'bs_count': bs_count,
                    'task_count': task_count,
                    'message': msg,
                }, status=409)
            messages.warning(request, msg)
            return redirect('manage:teachers')

    if target_assigned:
        batch.assign_teacher.add(teacher)
        message = f'Assigned {teacher.user.name} to {batch.name}.'
    else:
        batch.assign_teacher.remove(teacher)
        message = f'Removed {teacher.user.name} from {batch.name}.'

    if _is_ajax(request):
        return JsonResponse({
            'ok': True,
            'assigned': target_assigned,
            'teacher_id': teacher.id,
            'batch_id': batch.id,
            'message': message,
        })

    messages.success(request, message)
    return redirect('manage:teachers')


def _parse_month_param(raw_value):
    text = str(raw_value if raw_value is not None else '').strip()
    if not re.fullmatch(r'\d{4}-\d{2}', text):
        return None
    year, month = int(text[:4]), int(text[5:7])
    if month < 1 or month > 12:
        return None
    return datetime.date(year, month, 1)


@admin_required
def payments_list(request):
    this_month = current_dhaka_month()
    search_query = (request.GET.get('q') or '').strip()
    status_filter = (request.GET.get('status') or 'all').strip().lower()
    if status_filter not in ('all', Invoice.Status.UNPAID, Invoice.Status.PARTIAL, Invoice.Status.PAID):
        status_filter = 'all'

    raw_month = (request.GET.get('month') or '').strip()
    selected_month = _parse_month_param(raw_month)

    invoices_qs = (
        Invoice.objects.select_related('student', 'course', 'batch', 'enrollment')
        .order_by('-billing_month', 'student__name', 'id')
    )
    if selected_month is not None:
        invoices_qs = invoices_qs.filter(billing_month=selected_month)
    if status_filter != 'all':
        invoices_qs = invoices_qs.filter(status=status_filter)
    if search_query:
        invoices_qs = invoices_qs.filter(
            Q(student__name__icontains=search_query)
            | Q(student__email__icontains=search_query)
            | Q(student__phone__icontains=search_query)
            | Q(course__name__icontains=search_query)
        )

    agg = invoices_qs.aggregate(
        total_billed=Sum('amount'),
        total_paid=Sum('paid_amount'),
    )
    total_billed = agg['total_billed'] or 0
    total_paid = agg['total_paid'] or 0
    total_due = max(0, total_billed - total_paid)

    paginator = Paginator(invoices_qs, 25)
    page_obj = paginator.get_page(request.GET.get('page'))

    distinct_months = list(Invoice.objects.dates('billing_month', 'month', order='DESC'))
    if this_month not in distinct_months:
        distinct_months.insert(0, this_month)
        distinct_months.sort(reverse=True)

    params = {}
    if search_query:
        params['q'] = search_query
    if status_filter != 'all':
        params['status'] = status_filter
    if selected_month is not None:
        params['month'] = selected_month.strftime('%Y-%m')

    return render(request, 'admin_portal/payments.html', {
        'page_obj': page_obj,
        'this_month': this_month,
        'month_options': distinct_months,
        'selected_month': selected_month.strftime('%Y-%m') if selected_month else '',
        'status_filter': status_filter,
        'search_query': search_query,
        'query_params': urlencode(params),
        'total_billed': total_billed,
        'total_paid': total_paid,
        'total_due': total_due,
    })


@admin_required
@require_POST
def generate_invoices(request):
    raw_month = (request.POST.get('month') or '').strip()
    target_month = None
    if raw_month:
        target_month = _parse_month_param(raw_month)
        if target_month is None:
            messages.error(request, 'Invalid billing month format.')
            return redirect('manage:payments')

    result = generate_monthly_invoices(month=target_month)
    month_label = result['month'].strftime('%B %Y')
    if result['created'] > 0:
        messages.success(
            request,
            f"Generated {result['created']} invoice(s) for {month_label} ({result['skipped']} already existed).",
        )
    else:
        messages.info(
            request,
            f"No new invoices generated for {month_label} ({result['skipped']} already existed).",
        )
    return redirect('manage:payments')
