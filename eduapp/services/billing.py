import datetime
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from eduapp.models import AuthUser, Batch, BatchSubject, BlogPost, Enrollment, Invoice, Resource, Result, Task

DHAKA_TZ = ZoneInfo('Asia/Dhaka')


def shift_month(month_start, delta):
    """Shift a first-of-month date by `delta` calendar months."""
    total = (month_start.year * 12 + (month_start.month - 1)) + delta
    year, month_idx = divmod(total, 12)
    return datetime.date(year, month_idx + 1, 1)


def current_dhaka_month():
    """Return the first day of the current month in Asia/Dhaka time."""
    return timezone.localtime(timezone.now(), DHAKA_TZ).date().replace(day=1)


def total_approved_students_count():
    """Return distinct count of students with at least one approved enrollment."""
    return (
        AuthUser.objects.filter(enrollments__status=Enrollment.Status.APPROVED)
        .distinct()
        .count()
    )


def get_batch_enrolled_count(batch):
    """Return distinct count of students with an approved enrollment in the given batch."""
    if not batch or not batch.pk:
        return 0
    return (
        Enrollment.objects.filter(batch_id=batch.pk, status=Enrollment.Status.APPROVED)
        .values('student_id')
        .distinct()
        .count()
    )


def get_batch_free_seats_map():
    """Return {batch_id: free_seats} across all batches using approved enrollments."""
    counts = dict(
        Enrollment.objects.filter(status=Enrollment.Status.APPROVED, batch_id__isnull=False)
        .values('batch_id')
        .annotate(total=Count('student_id', distinct=True))
        .values_list('batch_id', 'total')
    )
    return {
        batch.id: batch.seat - counts.get(batch.id, 0)
        for batch in Batch.objects.all()
    }


def compute_seat_info(seat, enrolled_count):
    """Compute free seats, fill percentage, and full/nearly-full flags."""
    seat_total = max(0, int(seat or 0))
    enrolled = max(0, int(enrolled_count or 0))
    free = seat_total - enrolled
    nearly_full_threshold = max(1, seat_total // 10)
    is_full = free <= 0
    is_nearly_full = (not is_full) and (free <= nearly_full_threshold)
    percent_filled = 100 if seat_total == 0 else min(100, round((enrolled / seat_total) * 100))
    return {
        'seat': seat_total,
        'enrolled': enrolled,
        'free': free,
        'is_full': is_full,
        'is_nearly_full': is_nearly_full,
        'percent_filled': percent_filled,
    }


def get_batch_seat_info(batch):
    """Return compute_seat_info for a single Batch instance."""
    return compute_seat_info(batch.seat, get_batch_enrolled_count(batch))


def get_batch_dependencies(batch):
    """Return counts of records linked to a batch that must not be destroyed by deletion."""
    if not batch or not batch.pk:
        return {
            'enrollments': 0,
            'tasks': 0,
            'resources': 0,
            'subjects': 0,
            'students': 0,
        }
    return {
        'enrollments': Enrollment.objects.filter(batch_id=batch.pk).count(),
        'tasks': Task.objects.filter(batch_id=batch.pk).count(),
        'resources': Resource.objects.filter(batch_id=batch.pk).count(),
        'subjects': BatchSubject.objects.filter(batch_id=batch.pk).count(),
        'students': AuthUser.objects.filter(batch_id=batch.pk).count(),
    }


def get_batch_summaries():
    """Return all batches annotated with distinct approved student counts, seat info, and dependencies."""
    batches = (
        Batch.objects.annotate(
            approved_count=Count(
                'enrollments__student_id',
                filter=Q(enrollments__status=Enrollment.Status.APPROVED),
                distinct=True,
            )
        )
        .prefetch_related('course_set', 'assign_teacher__user')
        .order_by('-is_active', 'name', 'id')
    )
    enrollment_counts = dict(
        Enrollment.objects.filter(batch_id__isnull=False)
        .values('batch_id')
        .annotate(total=Count('id'))
        .values_list('batch_id', 'total')
    )
    task_counts = dict(
        Task.objects.values('batch_id')
        .annotate(total=Count('id'))
        .values_list('batch_id', 'total')
    )
    resource_counts = dict(
        Resource.objects.values('batch_id')
        .annotate(total=Count('id'))
        .values_list('batch_id', 'total')
    )
    subject_counts = dict(
        BatchSubject.objects.values('batch_id')
        .annotate(total=Count('id'))
        .values_list('batch_id', 'total')
    )
    student_link_counts = dict(
        AuthUser.objects.filter(batch_id__isnull=False)
        .values('batch_id')
        .annotate(total=Count('id'))
        .values_list('batch_id', 'total')
    )

    summaries = []
    for batch in batches:
        seat_info = compute_seat_info(batch.seat, batch.approved_count)
        deps = {
            'enrollments': enrollment_counts.get(batch.id, 0),
            'tasks': task_counts.get(batch.id, 0),
            'resources': resource_counts.get(batch.id, 0),
            'subjects': subject_counts.get(batch.id, 0),
            'students': student_link_counts.get(batch.id, 0),
        }
        summaries.append({
            'batch': batch,
            'courses': list(batch.course_set.all()),
            'teachers': [t for t in batch.assign_teacher.all() if t.is_active],
            'deps': deps,
            'can_delete': not any(deps.values()),
            **seat_info,
        })
    return summaries


def get_teacher_history_counts(teacher):
    """Return counts of a teacher's assigned batches and cascading history records."""
    if not teacher or not teacher.pk:
        return {'batches': 0, 'subjects': 0, 'tasks': 0, 'results': 0, 'posts': 0}
    return {
        'batches': teacher.batches.filter(is_active=True).count(),
        'subjects': BatchSubject.objects.filter(teacher_id=teacher.pk).count(),
        'tasks': Task.objects.filter(assign_teacher_id=teacher.pk).count(),
        'results': Result.objects.filter(assign_teacher_id=teacher.pk).count(),
        'posts': BlogPost.objects.filter(author_id=teacher.pk).count(),
    }


def approve_enrollment(enrollment_id, batch_id):
    """Approve a pending enrollment inside a transaction after checking batch seats."""
    with transaction.atomic():
        enrollment = (
            Enrollment.objects.select_for_update()
            .select_related('student', 'course')
            .filter(id=enrollment_id)
            .first()
        )
        if enrollment is None:
            return False, 'Enrollment not found.'
        if enrollment.status != Enrollment.Status.PENDING:
            return False, f'Enrollment for {enrollment.student.name} is already {enrollment.get_status_display().lower()}.'

        if not batch_id:
            return False, 'Please select a batch before approving.'

        batch = Batch.objects.select_for_update().filter(id=batch_id).first()
        if batch is None:
            return False, 'Selected batch was not found.'

        if not batch.is_active:
            return False, f'{batch.name} is inactive and cannot receive new enrollments.'

        if not enrollment.course.batch.filter(id=batch.id).exists():
            return False, f'{batch.name} is not linked to {enrollment.course.name}.'

        enrolled_count = get_batch_enrolled_count(batch)
        free_seats = batch.seat - enrolled_count
        if free_seats <= 0:
            return False, f'{batch.name} is full ({enrolled_count}/{batch.seat} seats filled, 0 free).'

        enrollment.status = Enrollment.Status.APPROVED
        enrollment.batch = batch
        enrollment.approved_at = timezone.now()
        enrollment.save(update_fields=['status', 'batch', 'approved_at'])

        # Keep AuthUser.batch synced so existing teacher pages continue working.
        if enrollment.student.batch_id != batch.id:
            enrollment.student.batch = batch
            enrollment.student.save(update_fields=['batch'])

        return True, f'Approved {enrollment.student.name} into {batch.name}.'


def reject_enrollment(enrollment_id):
    """Reject a pending enrollment inside a transaction."""
    with transaction.atomic():
        enrollment = (
            Enrollment.objects.select_for_update()
            .select_related('student', 'course')
            .filter(id=enrollment_id)
            .first()
        )
        if enrollment is None:
            return False, 'Enrollment not found.'
        if enrollment.status != Enrollment.Status.PENDING:
            return False, f'Enrollment for {enrollment.student.name} is already {enrollment.get_status_display().lower()}.'

        enrollment.status = Enrollment.Status.REJECTED
        enrollment.save(update_fields=['status'])
        return True, f'Rejected {enrollment.student.name} for {enrollment.course.name}.'


def get_seats_chart_data():
    """Build Chart.js payload for filled vs free seats per batch."""
    summaries = get_batch_summaries()
    labels = [row['batch'].name for row in summaries]
    filled = [row['enrolled'] for row in summaries]
    free = [max(0, row['free']) for row in summaries]
    return {
        'labels': labels,
        'filled': filled,
        'free': free,
        'has_data': bool(labels),
    }


def get_admissions_last_12_months():
    """Build Chart.js payload for monthly approved enrollments over the last 12 months."""
    this_month = current_dhaka_month()
    months = [shift_month(this_month, offset) for offset in range(-11, 1)]
    start_dt = datetime.datetime(months[0].year, months[0].month, 1, tzinfo=DHAKA_TZ)

    counts = {(m.year, m.month): 0 for m in months}
    approved_dates = Enrollment.objects.filter(
        status=Enrollment.Status.APPROVED,
        approved_at__isnull=False,
        approved_at__gte=start_dt,
    ).values_list('approved_at', flat=True)

    for dt in approved_dates:
        local_dt = timezone.localtime(dt, DHAKA_TZ)
        key = (local_dt.year, local_dt.month)
        if key in counts:
            counts[key] += 1

    labels = [m.strftime('%b %Y') for m in months]
    values = [counts[(m.year, m.month)] for m in months]
    return {
        'labels': labels,
        'values': values,
        'has_data': any(v > 0 for v in values),
    }


def generate_monthly_invoices(month=None):
    """Create monthly fee invoices idempotently for all active approved enrollments."""
    target_month = (month or current_dhaka_month()).replace(day=1)
    due_date = target_month.replace(day=10)

    with transaction.atomic():
        approved_enrollments = list(
            Enrollment.objects.filter(
                status=Enrollment.Status.APPROVED,
                student__is_active=True,
            )
            .select_related('student', 'course', 'batch')
            .order_by('id')
        )
        existing_ids = set(
            Invoice.objects.filter(billing_month=target_month)
            .values_list('enrollment_id', flat=True)
        )

        to_create = []
        skipped = 0
        for enrollment in approved_enrollments:
            if enrollment.id in existing_ids:
                skipped += 1
                continue
            if enrollment.approved_at is not None:
                approved_month = timezone.localtime(enrollment.approved_at, DHAKA_TZ).date().replace(day=1)
                if approved_month > target_month:
                    continue

            amount = max(0, int(enrollment.course.price or 0))
            status = Invoice.Status.PAID if amount == 0 else Invoice.Status.UNPAID
            to_create.append(
                Invoice(
                    student=enrollment.student,
                    enrollment=enrollment,
                    course=enrollment.course,
                    batch=enrollment.batch,
                    billing_month=target_month,
                    amount=amount,
                    paid_amount=0,
                    status=status,
                    due_date=due_date,
                )
            )

        if to_create:
            Invoice.objects.bulk_create(to_create)

    return {
        'created': len(to_create),
        'skipped': skipped,
        'month': target_month,
    }
