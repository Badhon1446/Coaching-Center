from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from eduapp.models import (
    AuthUser,
    Batch,
    BatchSubject,
    Enrollment,
    Resource,
    Result,
    Subject,
    Task,
    TaskIssu,
    TaskSubmissions,
)
from eduapp.views.decorators import teacher_required


def _teacher_batches_and_subjects(teacher):
    my_batches = Batch.objects.filter(assign_teacher=teacher)
    my_subjects = Subject.objects.filter(batch_subjects__teacher=teacher).distinct()
    assignments = BatchSubject.objects.filter(teacher=teacher).select_related('subject')
    subject_map = {}
    for a in assignments:
        subject_map.setdefault(a.batch_id, []).append(a.subject)
    batches = [{'batch': batch, 'subjects': subject_map.get(batch.id, [])} for batch in my_batches]
    return batches, my_subjects


@teacher_required
def teacher_dashboard(request):
    teacher = request.user.teacher
    tasks = (
        Task.objects.filter(assign_teacher=teacher)
        .select_related('batch', 'subject')
        .annotate(
            issues_count=Count('task_issu', distinct=True),
            submissions_count=Count('submission_task', distinct=True),
        )
        .order_by('-id')
    )
    batches, my_subjects = _teacher_batches_and_subjects(teacher)
    graded_exists = Result.objects.filter(
        task_id=OuterRef('task_id'),
        student_id=OuterRef('student_id'),
    )
    pending_submissions_count = (
        TaskSubmissions.objects.filter(task__assign_teacher=teacher)
        .annotate(is_graded=Exists(graded_exists))
        .filter(is_graded=False)
        .count()
    )
    open_issues_count = TaskIssu.objects.filter(task__assign_teacher=teacher).count()

    return render(request, 'teacher/dashboard.html', {
        'teacher': teacher,
        'batches': batches,
        'tasks': tasks,
        'subjects': my_subjects,
        'pending_submissions_count': pending_submissions_count,
        'open_issues_count': open_issues_count,
    })


@teacher_required
def teacher_tasks(request):
    teacher = request.user.teacher
    tasks = (
        Task.objects.filter(assign_teacher=teacher)
        .select_related('batch', 'subject')
        .annotate(
            issues_count=Count('task_issu', distinct=True),
            submissions_count=Count('submission_task', distinct=True),
        )
        .order_by('-dateline', '-id')
    )
    batches, my_subjects = _teacher_batches_and_subjects(teacher)
    return render(request, 'teacher/tasks.html', {
        'tasks': tasks,
        'batches': batches,
        'subjects': my_subjects,
    })


@teacher_required
def create_task(request):
    teacher = request.user.teacher
    if request.method == 'POST':
        title = (request.POST.get('title') or '').strip()
        subject_id = request.POST.get('subject')
        batch_id = request.POST.get('batch')
        dateline = request.POST.get('dateline')
        description = (request.POST.get('description') or '').strip()
        add_file = request.FILES.get('add_file')

        if not title or not subject_id or not batch_id or not dateline:
            messages.error(request, 'Title, subject, batch, and deadline are required.')
            return redirect('teacher:tasks')

        batch = get_object_or_404(Batch, id=batch_id, assign_teacher=teacher)
        subject = get_object_or_404(Subject, id=subject_id, batch_subjects__teacher=teacher)

        Task.objects.create(
            assign_teacher=teacher,
            title=title,
            subject=subject,
            batch=batch,
            dateline=dateline,
            description=description,
            add_file=add_file,
        )
        messages.success(request, 'Task created successfully.')
    return redirect('teacher:tasks')


@teacher_required
def update_task(request, id):
    teacher = request.user.teacher
    task = get_object_or_404(Task, id=id, assign_teacher=teacher)
    if request.method == 'POST':
        title = (request.POST.get('title') or '').strip()
        dateline = request.POST.get('dateline')
        description = (request.POST.get('description') or '').strip()
        if not title or not dateline:
            messages.error(request, 'Title and deadline are required.')
        else:
            task.title = title
            task.dateline = dateline
            task.description = description
            task.save()
            messages.success(request, 'Task updated successfully.')
    return redirect('teacher:task_detail', id=task.id)


@teacher_required
def details_teacher_task(request, id):
    teacher = request.user.teacher
    task = get_object_or_404(
        Task.objects.select_related('subject', 'batch', 'assign_teacher__user'),
        id=id,
        assign_teacher=teacher,
    )
    submissions = (
        TaskSubmissions.objects.filter(task=task)
        .select_related('student')
        .order_by('-submited_at')
    )
    issues = (
        TaskIssu.objects.filter(task=task)
        .select_related('student')
        .order_by('-created_at')
    )
    results_count = Result.objects.filter(task=task).count()
    return render(request, 'teacher/task_detail.html', {
        'task': task,
        'submissions': submissions,
        'issues': issues,
        'results_count': results_count,
    })


@teacher_required
@require_POST
def delete_task(request, id):
    task = get_object_or_404(Task, id=id, assign_teacher=request.user.teacher)
    task.delete()
    messages.success(request, 'Task has been deleted!')
    return redirect('teacher:tasks')


@teacher_required
def all_submissions(request):
    teacher = request.user.teacher
    submissions = (
        TaskSubmissions.objects.filter(task__assign_teacher=teacher)
        .select_related('student', 'task', 'task__subject', 'task__batch')
        .order_by('-submited_at')
    )
    return render(request, 'teacher/submissions.html', {
        'task': None,
        'submissions': submissions,
    })


@teacher_required
def show_task_submission(request, task_id):
    teacher = request.user.teacher
    task = get_object_or_404(Task, id=task_id, assign_teacher=teacher)
    submissions = (
        TaskSubmissions.objects.filter(task=task)
        .select_related('student', 'task', 'task__subject', 'task__batch')
        .order_by('-submited_at')
    )
    return render(request, 'teacher/submissions.html', {
        'task': task,
        'submissions': submissions,
    })


@teacher_required
def select_task(request):
    teacher = request.user.teacher
    tasks = (
        Task.objects.filter(assign_teacher=teacher)
        .select_related('batch', 'subject')
        .annotate(
            result_count=Count('result_task', distinct=True),
            submissions_count=Count('submission_task', distinct=True),
        )
        .order_by('dateline')
    )
    return render(request, 'teacher/results.html', {'tasks': tasks})


@teacher_required
def add_result(request, task_id):
    teacher = request.user.teacher
    task = get_object_or_404(Task, id=task_id, assign_teacher=teacher)
    students = (
        AuthUser.objects.filter(
            Q(batch=task.batch) | Q(enrollments__batch=task.batch, enrollments__status=Enrollment.Status.APPROVED),
            is_active=True,
        )
        .distinct()
        .order_by('id')
    )

    if request.method == 'POST':
        for student in students:
            marks = request.POST.get(f'marks_{student.id}')
            if marks:
                Result.objects.update_or_create(
                    student=student,
                    task=task,
                    defaults={'marks': marks, 'assign_teacher': teacher},
                )
        messages.success(request, 'Results saved successfully!')
        return redirect('teacher:add_result', task_id=task.id)

    existing = {r.student_id: r for r in Result.objects.filter(task=task)}
    rows = [{'student': s, 'result': existing.get(s.id)} for s in students]
    return render(request, 'teacher/add_result.html', {'task': task, 'rows': rows})


@teacher_required
def teacher_issues(request):
    teacher = request.user.teacher
    issues = (
        TaskIssu.objects.filter(task__assign_teacher=teacher)
        .select_related('task', 'task__subject', 'task__batch', 'student')
        .order_by('-created_at')
    )
    return render(request, 'teacher/issues.html', {'issues': issues})


@teacher_required
def add_resource(request):
    teacher = request.user.teacher
    batches = Batch.objects.filter(assign_teacher=teacher)
    # print("Teacher ID:", teacher.id)
    # print("Batches:", batches)
    # print("Batch Count:", batches.count())

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        description = request.POST.get('description', '').strip()
        resource_type = request.POST.get('resource_type')
        batch_id = request.POST.get('batch')
        file = request.FILES.get('file')
        video_file = request.FILES.get('video_file')
        video_url = request.POST.get('video_url', '').strip()

        if not title or not batch_id:
            messages.error(request, 'Title and batch are required.')
        elif resource_type not in dict(Resource.RESOURCE_TYPES):
            messages.error(request, 'Please select a valid resource type.')
        else:
            batch = batches.filter(pk=batch_id).first()
            if not batch:
                messages.error(request, 'Please select a batch assigned to you.')
            elif resource_type in ['lecture_sheet', 'documentation'] and not file:
                messages.error(request, 'Please upload a document.')
            elif resource_type == 'video' and bool(video_file) == bool(video_url):
                messages.error(request, 'Upload a video or provide a video URL, not both.')
            elif video_file and video_file.size > 20 * 1024 * 1024:
                messages.error(request, 'Video size cannot exceed 20 MB. Please provide a video URL instead.')
            else:
                resource = Resource(
                    title=title,
                    description=description,
                    resource_type=resource_type,
                    file=file if resource_type in ['lecture_sheet', 'documentation'] else None,
                    video_file=video_file if resource_type == 'video' else None,
                    video_url=video_url if resource_type == 'video' and video_url else None,
                    teacher=request.user,
                    batch=batch,
                )
                try:
                    resource.full_clean()
                    resource.save()
                    messages.success(request, 'Resource added successfully.')
                    return redirect('teacher:resources')
                except (ValidationError, ValueError) as error:
                    messages.error(request, str(error))

    return render(request, 'teacher/add_resource.html', {'batches': batches})


@teacher_required
def teacher_show_resource(request):
    resources = Resource.objects.filter(teacher=request.user).select_related('batch').order_by('-created_at')
    return render(request, 'teacher/resources.html', {'resources': resources})


@teacher_required
@require_POST
def delete_resource(request, id):
    resource = get_object_or_404(Resource, id=id, teacher=request.user)
    resource.delete()
    messages.success(request, 'Resource deleted.')
    return redirect('teacher:resources')


@teacher_required
def teacher_profile(request):
    user = request.user
    social_account = user.socialaccount_set.filter(provider='google').first()
    google_picture = social_account.extra_data.get('picture') if social_account else None
    return render(request, 'teacher/profile.html', {
        'profile': user,
        'teacher': user.teacher,
        'role': 'Teacher',
        'google_picture': google_picture,
    })
