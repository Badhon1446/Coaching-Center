from django.urls import path

from eduapp.views import admin_portal

app_name = 'manage'

urlpatterns = [
    path('', admin_portal.admin_dashboard, name='dashboard'),
    path('batches/', admin_portal.batches_list, name='batches'),
    path('batches/<int:batch_id>/', admin_portal.batch_detail, name='batch_detail'),
    path('enrollments/', admin_portal.enrollments_list, name='enrollments'),
    path('enrollments/<int:enrollment_id>/approve/', admin_portal.enrollment_approve, name='enrollment_approve'),
    path('enrollments/<int:enrollment_id>/reject/', admin_portal.enrollment_reject, name='enrollment_reject'),
    path('students/', admin_portal.students_list, name='students'),
    path('students/<int:user_id>/edit/', admin_portal.student_edit, name='student_edit'),
    path('students/<int:user_id>/toggle-active/', admin_portal.student_toggle_active, name='student_toggle_active'),
    path('teachers/', admin_portal.teachers_list, name='teachers'),
    path('teachers/add/', admin_portal.teacher_add, name='teacher_add'),
    path('teachers/<int:teacher_id>/toggle-batch/<int:batch_id>/', admin_portal.teacher_toggle_batch, name='teacher_toggle_batch'),
    path('courses/', admin_portal.courses_list, name='courses'),
    path('courses/<int:course_id>/fee/', admin_portal.course_update_fee, name='course_fee'),
    path('courses/<int:course_id>/toggle-published/', admin_portal.course_toggle_published, name='course_toggle_published'),
    path('courses/<int:course_id>/update/', admin_portal.course_update, name='course_update'),
]
