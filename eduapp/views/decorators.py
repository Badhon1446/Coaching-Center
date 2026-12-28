from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def teacher_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_teacher:
            messages.error(request, 'Only teachers can access this page.')
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)

    return _wrapped


def student_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if request.user.is_teacher:
            messages.error(request, 'Teachers cannot access student pages.')
            return redirect('teacher:dashboard')
        return view_func(request, *args, **kwargs)

    return _wrapped


def enrolled_required(view_func):
    @student_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_enrolled:
            messages.warning(request, 'You must have an approved enrollment to access this page.')
            return redirect('student:dashboard')
        return view_func(request, *args, **kwargs)

    return _wrapped


def admin_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_superuser:
            messages.error(request, 'Only administrators can access this page.')
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)

    return _wrapped
