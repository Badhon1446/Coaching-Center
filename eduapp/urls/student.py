from django.urls import path

from eduapp.views import student

app_name = 'student'

urlpatterns = [
    path('dashboard/', student.student_dashboard, name='dashboard'),
    path('tasks/', student.show_task, name='tasks'),
    path('tasks/<int:id>/', student.task_details_std, name='task_detail'),
    path('tasks/<int:id>/submit/', student.submit_task, name='task_submit'),
    path('tasks/<int:task_id>/issue/', student.submit_task_issue, name='task_issue'),
    path('results/', student.show_result, name='results'),
    path('library/', student.my_library, name='library'),
    path('profile/', student.student_profile, name='profile'),
    path('profile/edit/', student.student_edit_profile, name='edit_profile'),
    path('enroll/', student.enroll_catalog, name='enroll'),
    path('enroll/<slug:slug>/', student.enroll_course, name='enroll_course'),
]
