from django.urls import path

from eduapp.views import auth, blog, public

urlpatterns = [
    path('', public.home, name='home'),
    path('register/', auth.registration, name='register'),
    path('login/', auth.auth_login, name='login'),
    path('logout/', auth.user_logout, name='logout'),
    path('dashboard/', auth.dashboard, name='dashboard'),
    path('profile/', auth.profile_redirect, name='profile'),
    path('courses/<slug:slug>/', public.course_detail, name='course_detail'),
    path('blog/post/<slug:slug>/', public.blog_detail, name='blog_detail'),
    path('blog/post/<slug:slug>/like/', blog.blog_like, name='blog_like'),
    path('blog/post/<slug:slug>/comment/<int:comment_id>/reply/', blog.blog_reply, name='blog_reply'),
]
