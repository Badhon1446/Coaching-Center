from django.urls import path

from eduapp.views import blog, teacher

app_name = 'teacher'

urlpatterns = [
    path('dashboard/', teacher.teacher_dashboard, name='dashboard'),
    path('tasks/create/', teacher.create_task, name='task_create'),
    path('tasks/<int:id>/', teacher.details_teacher_task, name='task_detail'),
    path('tasks/<int:id>/update/', teacher.update_task, name='task_update'),
    path('tasks/<int:id>/delete/', teacher.delete_task, name='task_delete'),
    path('results/', teacher.select_task, name='results'),
    path('results/<int:task_id>/', teacher.add_result, name='add_result'),
    path('submissions/<int:task_id>/', teacher.show_task_submission, name='task_submissions'),
    path('resources/', teacher.teacher_show_resource, name='resources'),
    path('resources/add/', teacher.add_resource, name='add_resource'),
    path('resources/<int:id>/delete/', teacher.delete_resource, name='delete_resource'),
    path('profile/', teacher.teacher_profile, name='profile'),
    path('blog/create/', blog.blog_create, name='blog_create'),
    path('blog/post/<slug:slug>/edit/', blog.blog_edit, name='blog_edit'),
    path('blog/post/<slug:slug>/delete/', blog.blog_delete, name='blog_delete'),
]
