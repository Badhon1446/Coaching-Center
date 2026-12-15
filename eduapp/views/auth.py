from django.contrib import messages
from django.contrib.auth import login as user_login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from eduapp.form import LoginForm, RegisterForm
from eduapp.models import AuthUser


def _get_safe_next_url(request):
    next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return None


def registration(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            user_login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            messages.success(request, 'Account created successfully! Browse courses below to enroll.')
            return redirect('student:dashboard')
    else:
        form = RegisterForm()

    return render(request, 'public/register.html', {'form': form})


def auth_login(request):
    next_url = _get_safe_next_url(request)

    if request.user.is_authenticated:
        return redirect(next_url or 'dashboard')

    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email'].strip().lower()
            password = form.cleaned_data['password']
            user = AuthUser.objects.filter(email__iexact=email).first()

            if user is None or not user.check_password(password):
                form.add_error(None, 'Invalid email or password.')
            elif not user.is_active:
                form.add_error(None, 'Your account is inactive. Please contact an administrator.')
                messages.error(request, 'Your account is inactive. Please contact an administrator.')
            else:
                user_login(request, user, backend='django.contrib.auth.backends.ModelBackend')
                request.session.set_expiry(86400 * 7)
                messages.success(request, 'Welcome back!')
                return redirect(next_url or 'dashboard')
    else:
        form = LoginForm()

    return render(request, 'public/login.html', {
        'form': form,
        'next': next_url or '',
    })


def user_logout(request):
    logout(request)
    return redirect('login')


@login_required
def dashboard(request):
    if request.user.is_teacher:
        return redirect('teacher:dashboard')
    if request.user.is_superuser:
        messages.info(request, 'Admin accounts without a teacher profile are managed through the admin panel.')
        return render(request, 'public/admin_notice.html')
    return redirect('student:dashboard')


@login_required
def profile_redirect(request):
    if request.user.is_teacher:
        return redirect('teacher:profile')
    if request.user.is_superuser:
        return redirect('/admin/')
    return redirect('student:profile')
