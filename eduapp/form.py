from django import forms
from django.contrib.auth.password_validation import validate_password

from .models import AuthUser, BlogComment, BlogPost, TaskSubmissions


class LoginForm(forms.Form):
    email = forms.EmailField(
        label='Email Address',
        widget=forms.EmailInput(attrs={
            'class': 'sd-input',
            'placeholder': 'you@example.com',
            'autocomplete': 'email',
        }),
    )
    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'class': 'sd-input',
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        }),
    )


class RegisterForm(forms.Form):
    name = forms.CharField(
        label='Full Name',
        max_length=250,
        widget=forms.TextInput(attrs={
            'class': 'sd-input',
            'placeholder': 'Enter your full name',
            'autocomplete': 'name',
        }),
    )
    email = forms.EmailField(
        label='Email Address',
        widget=forms.EmailInput(attrs={
            'class': 'sd-input',
            'placeholder': 'you@example.com',
            'autocomplete': 'email',
        }),
    )
    phone = forms.CharField(
        label='Phone Number',
        max_length=11,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'sd-input',
            'placeholder': '01XXXXXXXXX',
            'autocomplete': 'tel',
        }),
    )
    address = forms.CharField(
        label='Address',
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'sd-input',
            'rows': 2,
            'placeholder': 'Enter your address (optional)',
        }),
    )
    password1 = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'class': 'sd-input',
            'placeholder': 'Create a strong password',
            'autocomplete': 'new-password',
        }),
    )
    password2 = forms.CharField(
        label='Confirm Password',
        widget=forms.PasswordInput(attrs={
            'class': 'sd-input',
            'placeholder': 'Re-enter your password',
            'autocomplete': 'new-password',
        }),
    )

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if AuthUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')

        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'Passwords do not match.')

        if password1:
            temp_user = AuthUser(
                name=cleaned_data.get('name', ''),
                email=cleaned_data.get('email', ''),
            )
            try:
                validate_password(password1, user=temp_user)
            except forms.ValidationError as exc:
                self.add_error('password1', exc)

        return cleaned_data

    def save(self):
        return AuthUser.objects.create_user(
            email=self.cleaned_data['email'],
            password=self.cleaned_data['password1'],
            name=self.cleaned_data['name'].strip(),
            phone=(self.cleaned_data.get('phone') or '').strip(),
            address=(self.cleaned_data.get('address') or '').strip(),
            is_active=True,
        )


class TaskSubmissionForm(forms.ModelForm):
    class Meta:
        model = TaskSubmissions
        fields = ['answer', 'upload', 'note']


class BlogPostForm(forms.ModelForm):
    class Meta:
        model = BlogPost
        fields = ['title', 'category', 'excerpt', 'content', 'cover_image', 'status']

        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'sd-input',
                'placeholder': 'Enter post title',
            }),
            'category': forms.Select(attrs={
                'class': 'sd-input',
            }),
            'excerpt': forms.Textarea(attrs={
                'class': 'sd-input',
                'rows': 3,
                'placeholder': 'Write a short description...',
            }),
            'content': forms.Textarea(attrs={
                'class': 'sd-input',
                'rows': 10,
                'placeholder': 'Write your post...',
            }),
            'cover_image': forms.ClearableFileInput(attrs={
                'class': 'sd-input',
            }),
            'status': forms.Select(attrs={
                'class': 'sd-input',
            }),
        }


class BlogCommentForm(forms.ModelForm):
    class Meta:
        model = BlogComment
        fields = ['content']

        widgets = {
            'content': forms.Textarea(attrs={
                'class': 'sd-input',
                'rows': 3,
                'placeholder': 'Write your comment...',
            }),
        }
