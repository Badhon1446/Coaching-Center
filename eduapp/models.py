from django.db import models
from django.contrib.auth.models import AbstractBaseUser,BaseUserManager,PermissionsMixin
# Create your models here.

class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(email, password, **extra_fields)



class AuthUser(AbstractBaseUser,PermissionsMixin):
    name = models.CharField(max_length=250)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=150)
    phone = models.CharField(max_length=11, blank=True, default="")
    batch = models.ForeignKey('Batch',on_delete=models.SET_NULL,null=True,blank=True,related_name='students')
    address = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    is_superuser = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    profile_picture = models.ImageField(upload_to='profile_pictures/',blank=True,null=True)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']
    objects = CustomUserManager()

    @property
    def is_teacher(self):
        try:
            return self.teacher is not None and self.teacher.is_active
        except Teacher.DoesNotExist:
            return False

    @property
    def is_enrolled(self):
        return self.enrollments.filter(status=Enrollment.Status.APPROVED).exists()

    @property
    def approved_batches(self):
        batch_ids = list(
            self.enrollments.filter(status=Enrollment.Status.APPROVED, batch__isnull=False)
            .values_list('batch_id', flat=True)
        )
        if not batch_ids and self.batch_id and self.is_enrolled:
            batch_ids = [self.batch_id]
        return Batch.objects.filter(id__in=batch_ids)

    def __str__(self):
        return self.name
    class Meta:
        db_table = 'User'

class Subject(models.Model):
    name = models.CharField(max_length=250)
    is_active = models.BooleanField(default=False)
    create_by = models.ForeignKey(AuthUser,on_delete=models.CASCADE,related_name='create_sub')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
    class Meta:
        db_table = 'Subject'

class Batch(models.Model):
    name = models.CharField(max_length=150)
    assign_teacher = models.ManyToManyField('Teacher',related_name='batches',blank=True)
    start_date = models.DateTimeField()
    seat = models.BigIntegerField()
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def student_count(self):
        from eduapp.services.billing import get_batch_enrolled_count
        return get_batch_enrolled_count(self)

    def available_seat(self):
        return self.seat - self.student_count()

    def __str__(self):
        return f"{self.name} - {self.available_seat()}"
    class Meta:
        db_table = 'Btach'

class Teacher(models.Model):
    user = models.OneToOneField(AuthUser,on_delete=models.CASCADE,related_name='teacher')
    designation = models.CharField(max_length=250)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.user.name
    class Meta:
        db_table = 'Teacher'

class BatchSubject(models.Model):
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name='batch_subjects')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='batch_subjects')
    teacher = models.ForeignKey(Teacher, on_delete=models.CASCADE, related_name='batch_subjects')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.batch} - {self.subject} - ({self.teacher})"
    class Meta:
        db_table = 'BatchSubject'
        unique_together = ('batch', 'subject', 'teacher')

class Course(models.Model):
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    batch = models.ManyToManyField(Batch, blank=True)
    seats = models.IntegerField()
    short_description = models.CharField(max_length=300, blank=True, default='')
    descriptions = models.CharField(max_length=300, blank=True, default='')
    details = models.TextField(blank=True, default='')
    cover_image = models.ImageField(upload_to='courses/covers/', blank=True, null=True)
    price = models.IntegerField()
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or 'course'
            slug = base_slug
            if Course.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base_slug}-{uuid4().hex[:8]}'
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    class Meta:
        db_table = 'Course'


class Enrollment(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    student = models.ForeignKey(AuthUser, on_delete=models.CASCADE, related_name='enrollments')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='enrollments')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='enrollments')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student.name} - {self.course.name} ({self.status})"

    class Meta:
        db_table = 'Enrollment'
        constraints = [
            models.UniqueConstraint(fields=['student', 'course'], name='unique_student_course_enrollment')
        ]
        ordering = ['-created_at']


class Invoice(models.Model):
    class Status(models.TextChoices):
        UNPAID = 'unpaid', 'Unpaid'
        PARTIAL = 'partial', 'Partial'
        PAID = 'paid', 'Paid'

    student = models.ForeignKey(AuthUser, on_delete=models.CASCADE, related_name='invoices')
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='invoices')
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name='invoices')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='invoices')
    billing_month = models.DateField()
    amount = models.PositiveIntegerField()
    paid_amount = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNPAID)
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def due_amount(self):
        return max(0, int(self.amount or 0) - int(self.paid_amount or 0))

    def refresh_status(self, save=True):
        if self.amount == 0 or self.paid_amount >= self.amount:
            self.status = self.Status.PAID
        elif self.paid_amount > 0:
            self.status = self.Status.PARTIAL
        else:
            self.status = self.Status.UNPAID
        if save and self.pk:
            self.save(update_fields=['paid_amount', 'status', 'updated_at'])
        return self.status

    def __str__(self):
        return f"INV-{self.id or 'new'} | {self.student.name} | {self.course.name} ({self.billing_month:%b %Y})"

    class Meta:
        db_table = 'Invoice'
        ordering = ['-billing_month', '-created_at', '-id']
        constraints = [
            models.UniqueConstraint(fields=['enrollment', 'billing_month'], name='unique_enrollment_month_invoice')
        ]
        indexes = [
            models.Index(fields=['billing_month', 'status']),
            models.Index(fields=['student', 'billing_month']),
        ]

class Task(models.Model):
    assign_teacher = models.ForeignKey(Teacher,on_delete=models.CASCADE,related_name='task_teacher')
    title = models.CharField(max_length=300)
    subject = models.ForeignKey(Subject,on_delete=models.CASCADE)
    batch = models.ForeignKey(Batch,on_delete=models.CASCADE,related_name='task_batch')
    dateline = models.DateTimeField()
    add_file = models.FileField(upload_to='task/',blank=True,null=True)
    description = models.TextField()

    def __str__(self):
        return self.title
    class Meta:
        db_table = 'Task'

class TaskSubmissions(models.Model):
    student = models.ForeignKey(AuthUser,on_delete=models.CASCADE,related_name='student_submission')
    task = models.ForeignKey(Task,on_delete=models.CASCADE,related_name='submission_task')
    upload = models.FileField(upload_to='submission_answer/',blank=True,null=True)
    answer = models.TextField(blank=True,null=True)
    note = models.CharField(max_length=250,blank=True,null=True)
    submited_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student.name} - {self.task.title}"
    class Meta:
        db_table = 'Submission'


class TaskIssu(models.Model):
    task = models.ForeignKey(Task,on_delete=models.CASCADE,related_name='task_issu')
    student = models.ForeignKey(AuthUser,on_delete=models.CASCADE,related_name='student_issu')
    issu = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.task} - {self.student}"
    class Meta:
        db_table = 'TaskIssu'
    
class Result(models.Model):
    student = models.ForeignKey(AuthUser,on_delete=models.CASCADE,related_name='result')
    task = models.ForeignKey(Task,on_delete=models.CASCADE,related_name='result_task')
    marks = models.DecimalField(max_digits=4, decimal_places=2,default=0)
    assign_teacher = models.ForeignKey(Teacher,on_delete=models.CASCADE,related_name='result_teacher')
    upload_result = models.FileField(upload_to='result/',blank=True,null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.student} - {self.task}, - {self.marks}"
    class Meta:
        db_table = 'Result'     
        unique_together = ('student', 'task')


# class Post(models.Model):
#     title = models.CharField(max_length=250)

from django.core.validators import FileExtensionValidator

class Resource(models.Model):
    RESOURCE_TYPES = [
        ('lecture_sheet', 'Lecture Sheet'),
        ('documentation', 'Documentation'),
        ('video', 'Video'),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)
    resource_type = models.CharField(max_length=20, choices=RESOURCE_TYPES)
    file = models.FileField(upload_to='resources/files/',blank=True,null=True,validators=[FileExtensionValidator(['pdf', 'doc', 'docx'])])
    video_file = models.FileField(upload_to='resources/videos/', blank=True,null=True,validators=[FileExtensionValidator(['mp4', 'webm', 'mov'])])
    video_url = models.URLField(blank=True, null=True)
    teacher = models.ForeignKey('AuthUser',on_delete=models.CASCADE, related_name='uploaded_resources')
    batch = models.ForeignKey('Batch',on_delete=models.CASCADE,related_name='resources')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if self.video_file and self.video_file.size > 20 * 1024 * 1024:
            raise ValueError("Video file size cannot exceed 20 MB.")
        super().save(*args, **kwargs)

    class Meta:
        db_table = 'Resource'



# for blog post in home page



from django.conf import settings
from django.db import models
from django.utils.text import slugify
from django.utils import timezone
from uuid import uuid4


class BlogCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.CharField(max_length=250, blank=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name) or f"category-{uuid4().hex[:8]}"
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    class Meta:
        db_table = 'BlogCategory'
        ordering = ['name']


class BlogPost(models.Model):

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        PUBLISHED = 'published', 'Published'

    author = models.ForeignKey(Teacher,on_delete=models.CASCADE,related_name='blog_posts')
    category = models.ForeignKey(BlogCategory, on_delete=models.SET_NULL, null=True,blank=True,related_name='posts')
    title = models.CharField(max_length=250)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    excerpt = models.CharField(max_length=350, blank=True)
    content = models.TextField()
    cover_image = models.ImageField(upload_to='blog/covers/', blank=True,null=True)
    cover_image_url = models.URLField(max_length=500, blank=True)
    status = models.CharField(max_length=20,choices=Status.choices,default=Status.DRAFT)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title) or 'post'
            self.slug = base_slug

            if BlogPost.objects.filter(slug=self.slug).exclude(pk=self.pk).exists():
                self.slug = f'{base_slug}-{uuid4().hex[:8]}'

        if self.status == self.Status.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()

        super().save(*args, **kwargs)

    @property
    def total_likes(self):
        return self.likes.count()

    @property
    def total_comments(self):
        return self.comments.count()

    def __str__(self):
        return self.title

    class Meta:
        db_table = 'BlogPost'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-published_at']),
        ]


class BlogComment(models.Model):
    post = models.ForeignKey(BlogPost,on_delete=models.CASCADE,related_name='comments')
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE, related_name='blog_comments')
    parent = models.ForeignKey('self',on_delete=models.CASCADE,null=True,blank=True,related_name='replies')
    content = models.TextField(max_length=2000)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.name} - {self.post.title}'

    class Meta:
        db_table = 'BlogComment'
        ordering = ['created_at']


class BlogLike(models.Model):
    post = models.ForeignKey(BlogPost,on_delete=models.CASCADE,related_name='likes')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,related_name='blog_likes')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.user.name} liked {self.post.title}'

    class Meta:
        db_table = 'BlogLike'
        constraints = [
            models.UniqueConstraint(fields=['post', 'user'],name='unique_blog_post_like' )
        ]
        ordering = ['-created_at']
