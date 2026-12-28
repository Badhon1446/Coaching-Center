from django.db.models import Count, Q

from eduapp.models import AuthUser, Batch, Enrollment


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


def get_batch_summaries():
    """Return all batches annotated with distinct approved student counts and seat info."""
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
    summaries = []
    for batch in batches:
        seat_info = compute_seat_info(batch.seat, batch.approved_count)
        summaries.append({
            'batch': batch,
            'courses': list(batch.course_set.all()),
            'teachers': list(batch.assign_teacher.all()),
            **seat_info,
        })
    return summaries
