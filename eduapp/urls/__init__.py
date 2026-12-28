from django.urls import include, path

urlpatterns = [
    path('', include('eduapp.urls.public')),
    path('student/', include('eduapp.urls.student')),
    path('teacher/', include('eduapp.urls.teacher')),
    path('manage/', include('eduapp.urls.admin_portal')),
]
