from django.urls import path

from eduapp.views import admin_portal

app_name = 'manage'

urlpatterns = [
    path('', admin_portal.admin_dashboard, name='dashboard'),
    path('courses/', admin_portal.courses_list, name='courses'),
    path('courses/<int:course_id>/fee/', admin_portal.course_update_fee, name='course_fee'),
    path('courses/<int:course_id>/toggle-published/', admin_portal.course_toggle_published, name='course_toggle_published'),
    path('courses/<int:course_id>/update/', admin_portal.course_update, name='course_update'),
]
