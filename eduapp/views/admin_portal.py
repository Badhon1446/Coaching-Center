from django.shortcuts import render

from eduapp.models import AuthUser, Batch, Enrollment, Teacher
from eduapp.views.decorators import admin_required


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
