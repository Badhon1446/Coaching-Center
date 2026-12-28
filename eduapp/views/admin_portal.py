import json
import re

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from eduapp.models import AuthUser, Batch, Course, Enrollment, Teacher
from eduapp.views.decorators import admin_required


def _parse_non_negative_int(raw_value):
    text = str(raw_value if raw_value is not None else '').strip()
    if not re.fullmatch(r'\d+', text):
        return None
    return int(text)


def _is_ajax(request):
    return (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in (request.headers.get('Accept') or '')
    )


@admin_required
def admin_dashboard(request):
    total_students = (
        AuthUser.objects.filter(enrollments__status=Enrollment.Status.APPROVED)
        .distinct()
        .count()
    )
    total_teachers = Teacher.objects.count()
    active_batches = Batch.objects.filter(is_active=True).count()

    return render(request, 'admin_portal/dashboard.html', {
        'total_students': total_students,
        'total_teachers': total_teachers,
        'active_batches': active_batches,
    })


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
