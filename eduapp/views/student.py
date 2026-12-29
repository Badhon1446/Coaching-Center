from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from eduapp.form import TaskSubmissionForm
from eduapp.models import Batch, Course, Enrollment, Resource, Result, Task, TaskIssu, TaskSubmissions
from eduapp.views.decorators import enrolled_required, student_required


def _student_tasks(user):
    return (
        Task.objects.filter(batch__in=user.approved_batches)
        .select_related('subject', 'batch')
        .order_by('-dateline')
    )


@student_required
def student_dashboard(request):
    user = request.user
    enrollments = list(
        Enrollment.objects.filter(student=user)
        .select_related('course', 'batch')
        .order_by('-created_at')
    )
    approved_enrollments = [e for e in enrollments if e.status == Enrollment.Status.APPROVED]
    pending_enrollments = [e for e in enrollments if e.status == Enrollment.Status.PENDING]
    rejected_enrollments = [e for e in enrollments if e.status == Enrollment.Status.REJECTED]

    context = {
        'enrollments': enrollments,
        'approved_enrollments': approved_enrollments,
        'pending_enrollments': pending_enrollments,
        'rejected_enrollments': rejected_enrollments,
    }

    if user.is_enrolled:
        approved_batches = user.approved_batches
        tasks = _student_tasks(user)
        results = (
            Result.objects.filter(student=user, task__batch__in=approved_batches)
            .select_related('task', 'task__subject')
            .order_by('-created_at')
        )
        resources_count = Resource.objects.filter(batch__in=approved_batches).count()
        context.update({
            'approved_batches': approved_batches,
            'tasks': tasks,
            'results': results,
            'resources_count': resources_count,
        })
    else:
        enrollment_by_course = {e.course_id: e for e in enrollments}
        courses = Course.objects.filter(is_published=True).prefetch_related('batch').order_by('-created_at')[:6]
        course_cards = []
        for c in courses:
            batches = list(c.batch.all())
            course_cards.append({
                'course': c,
                'enrollment': enrollment_by_course.get(c.id),
                'has_only_inactive_batches': bool(batches) and not any(b.is_active for b in batches),
            })
        context['course_cards'] = course_cards

    return render(request, 'student/dashboard.html', context)


@enrolled_required
def show_task(request):
    return render(request, 'student/tasks.html', {'tasks': _student_tasks(request.user)})


@enrolled_required
def task_details_std(request, id):
    task = get_object_or_404(
        Task.objects.select_related('subject', 'batch', 'assign_teacher__user'),
        id=id,
        batch__in=request.user.approved_batches,
    )
    submission = TaskSubmissions.objects.filter(student=request.user, task=task).first()
    return render(request, 'student/task_detail.html', {
        'task': task,
        'submission': submission,
    })


@enrolled_required
def submit_task(request, id):
    user = request.user
    task = get_object_or_404(Task, id=id, batch__in=user.approved_batches)
    submission = TaskSubmissions.objects.filter(student=user, task=task).first()

    if request.method == 'POST':
        form = TaskSubmissionForm(request.POST, request.FILES, instance=submission)
        if form.is_valid():
            answer = form.cleaned_data.get('answer')
            upload = form.cleaned_data.get('upload')

            if not (answer and answer.strip()) and not upload and not (submission and submission.upload):
                messages.error(request, 'Please write an answer or upload a file.')
            else:
                submit = form.save(commit=False)
                submit.student = user
                submit.task = task
                submit.save()
                messages.success(request, 'Your task has been submitted successfully!')
                return redirect('student:task_detail', id=task.id)
        else:
            messages.error(request, 'Please check the submission.')
    else:
        form = TaskSubmissionForm(instance=submission)

    return render(request, 'student/task_submit.html', {
        'task': task,
        'student': user,
        'form': form,
        'submission': submission,
    })


@enrolled_required
@require_POST
def submit_task_issue(request, task_id):
    task = get_object_or_404(Task, id=task_id, batch__in=request.user.approved_batches)
    text = request.POST.get('issu', '').strip()
    if not text:
        messages.error(request, 'Please write your issue first.')
    else:
        TaskIssu.objects.create(task=task, student=request.user, issu=text)
        messages.success(request, 'Your issue has been sent to the teacher.')

    referer = request.META.get('HTTP_REFERER', '')
    if referer and url_has_allowed_host_and_scheme(
        referer, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(referer)
    return redirect('student:task_detail', id=task.id)


@enrolled_required
def show_result(request):
    results = (
        Result.objects.filter(student=request.user, task__batch__in=request.user.approved_batches)
        .select_related('task', 'task__subject', 'task__batch')
        .order_by('-created_at')
    )
    return render(request, 'student/results.html', {'results': results})


@enrolled_required
def my_library(request):
    resources = (
        Resource.objects.filter(batch__in=request.user.approved_batches)
        .select_related('teacher', 'batch')
        .order_by('-created_at')
    )
    return render(request, 'student/library.html', {'resources': resources})


@student_required
def student_profile(request):
    user = request.user
    social_account = user.socialaccount_set.filter(provider='google').first()
    google_picture = social_account.extra_data.get('picture') if social_account else None
    approved_enrollments = user.enrollments.filter(status=Enrollment.Status.APPROVED).select_related('course', 'batch')
    return render(request, 'student/profile.html', {
        'profile': user,
        'teacher': None,
        'role': 'Student',
        'google_picture': google_picture,
        'approved_enrollments': approved_enrollments,
    })

# from django.shortcuts import render, redirect
# from django.contrib import messages

@student_required
def student_edit_profile(request):
    user = request.user

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        profile_picture = request.FILES.get('profile_picture')

        # Validation
        if not name:
            messages.error(request, 'Full name is required.')
            return redirect('student:edit_profile')

        if len(phone) > 11:
            messages.error(request, 'Phone number cannot exceed 11 characters.')
            return redirect('student:edit_profile')

        # Update profile information
        user.name = name
        user.phone = phone
        user.address = address

        if profile_picture:
            user.profile_picture = profile_picture

        user.save()

        messages.success(request, 'Your profile has been updated successfully.')
        return redirect('student:profile')

    social_account = user.socialaccount_set.filter(
        provider='google'
    ).first()

    google_picture = (
        social_account.extra_data.get('picture')
        if social_account else None
    )

    return render(request, 'student/edit_profile.html', {
        'profile': user,
        'google_picture': google_picture,
    })


@student_required
def enroll_catalog(request):
    courses = Course.objects.filter(is_published=True).prefetch_related('batch').order_by('-created_at')
    enrollments = {
        e.course_id: e
        for e in Enrollment.objects.filter(student=request.user).select_related('course', 'batch')
    }
    course_rows = []
    for c in courses:
        batches = list(c.batch.all())
        course_rows.append({
            'course': c,
            'enrollment': enrollments.get(c.id),
            'has_only_inactive_batches': bool(batches) and not any(b.is_active for b in batches),
        })
    return render(request, 'student/enroll.html', {
        'course_rows': course_rows,
    })


@student_required
@require_POST
def enroll_course(request, slug):
    course = get_object_or_404(Course, slug=slug, is_published=True)

    raw_batch_id = (request.POST.get('batch_id') or request.POST.get('batch') or '').strip()
    if raw_batch_id:
        if not raw_batch_id.isdigit():
            messages.error(request, 'Invalid batch selected.')
            return redirect('course_detail', slug=course.slug)
        batch = Batch.objects.filter(id=int(raw_batch_id)).first()
        if batch is None or not course.batch.filter(id=batch.id).exists():
            messages.error(request, 'Selected batch is not available for this course.')
            return redirect('course_detail', slug=course.slug)
        if not batch.is_active:
            messages.error(request, f'{batch.name} is inactive and cannot receive new enrollments.')
            return redirect('course_detail', slug=course.slug)

    if course.batch.exists() and not course.batch.filter(is_active=True).exists():
        messages.error(request, f'{course.name} has no active batches open for enrollment.')
        return redirect('course_detail', slug=course.slug)

    enrollment, created = Enrollment.objects.get_or_create(
        student=request.user,
        course=course,
        defaults={'status': Enrollment.Status.PENDING},
    )
    if created:
        messages.success(request, f'Enrollment request submitted for {course.name}. Waiting for admin approval.')
    else:
        messages.info(request, f'You already have a {enrollment.get_status_display().lower()} enrollment for {course.name}.')
    return redirect('course_detail', slug=course.slug)
