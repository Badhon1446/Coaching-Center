from django.contrib import messages
from django.contrib.auth import login as user_login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from eduapp.models import AuthUser, Batch


def registration(request):
    batches = Batch.objects.all()
    if request.method == 'POST':
        name = request.POST.get('name')
        email = request.POST.get('email')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')
        phone = request.POST.get('phone')
        batch_id = request.POST.get('batch')
        address = request.POST.get('address')
        is_active = request.POST.get('checkbox')

        if AuthUser.objects.filter(email=email).exists():
            messages.error(request, 'Email already exists!')
            return render(request, 'public/register.html', {'batches': batches})

        if password1 != password2:
            messages.error(request, 'Passwords must match!')
            return render(request, 'public/register.html', {'batches': batches})

        batch = Batch.objects.get(id=batch_id)
        user = AuthUser.objects.create(
            name=name,
            email=email,
            password=password1,
            phone=phone,
            batch=batch,
            address=address,
            is_active=bool(is_active),
        )
        user.set_password(password1)
        user.save()
        user_login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        messages.success(request, 'User created successfully.')
        return redirect('home')

    return render(request, 'public/register.html', {'batches': batches})


def auth_login(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        password = request.POST.get('password')

        if not AuthUser.objects.filter(email=email).exists():
            messages.error(request, 'Email does not exist!')
            return render(request, 'public/login.html')

        user = AuthUser.objects.get(email=email)

        if not user.check_password(password):
            messages.error(request, 'Invalid password!')
            return render(request, 'public/login.html')

        user_login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        request.session.set_expiry(86400 * 7)
        messages.success(request, 'Login success!')
        return redirect('home')
    return render(request, 'public/login.html')


def user_logout(request):
    logout(request)
    return redirect('login')


@login_required
def dashboard(request):
    if request.user.is_teacher:
        return redirect('teacher:dashboard')
    return redirect('student:dashboard')


@login_required
def profile_redirect(request):
    if request.user.is_teacher:
        return redirect('teacher:profile')
    return redirect('student:profile')
