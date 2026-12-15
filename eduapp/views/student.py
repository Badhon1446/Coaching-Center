from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from eduapp.form import TaskSubmissionForm
from eduapp.models import Resource, Result, Task, TaskIssu, TaskSubmissions
from eduapp.views.decorators import enrolled_required, student_required


def _student_tasks(user):
    return Task.objects.filter(batch=user.batch).select_related('subject').order_by('-dateline')


@student_required
def student_dashboard(request):
    user = request.user
    tasks = Task.objects.filter(batch=user.batch)
    results = Result.objects.filter(task__batch=user.batch, student=user)
    return render(request, 'student/dashboard.html', {
        'tasks': tasks,
        'results': results,
    })


@enrolled_required
def show_task(request):
    return render(request, 'student/tasks.html', {'tasks': _student_tasks(request.user)})


@enrolled_required
def task_details_std(request, id):
    task = get_object_or_404(Task, id=id)
    return render(request, 'student/task_detail.html', {'task': task})


@enrolled_required
def submit_task(request, id):
    user = request.user
    task = get_object_or_404(Task, id=id, batch=user.batch)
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
    task = get_object_or_404(Task, id=task_id)
    text = request.POST.get('issu', '').strip()
    if not text:
        messages.error(request, 'Please write your issue first.')
    else:
        TaskIssu.objects.create(task=task, student=request.user, issu=text)
        messages.success(request, 'Your issue has been sent to the teacher.')
    return redirect(request.META.get('HTTP_REFERER') or 'student:dashboard')


@enrolled_required
def show_result(request):
    results = (
        Result.objects.filter(student=request.user)
        .select_related('task', 'task__subject', 'task__batch')
        .order_by('-created_at')
    )
    return render(request, 'student/results.html', {'results': results})


@enrolled_required
def my_library(request):
    resources = (
        Resource.objects.filter(batch=request.user.batch)
        .select_related('teacher', 'batch')
        .order_by('-created_at')
    )
    return render(request, 'student/library.html', {'resources': resources})


@student_required
def student_profile(request):
    user = request.user
    social_account = user.socialaccount_set.filter(provider='google').first()
    google_picture = social_account.extra_data.get('picture') if social_account else None
    return render(request, 'student/profile.html', {
        'profile': user,
        'teacher': None,
        'role': 'Student',
        'google_picture': google_picture,
    })
