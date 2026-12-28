from django.urls import path

from eduapp.views import admin_portal

app_name = 'manage'

urlpatterns = [
    path('', admin_portal.admin_dashboard, name='dashboard'),
]
