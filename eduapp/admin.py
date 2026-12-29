from django.contrib import admin
from django.utils import timezone
from .models import Subject,Teacher, Batch,Task,Course,Enrollment,AuthUser,BatchSubject,Result,TaskIssu,TaskSubmissions,Resource,BlogCategory,BlogComment,BlogLike,BlogPost,Invoice
# Register your models here.

@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):

    exclude = ['create_by']

    def has_add_permission(self, request):
        return request.user.is_superuser

    def save_model(self, request, obj, form, change):
        obj.create_by = request.user
        super().save_model(request, obj, form, change)

@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ['user', 'designation', 'is_active']
    list_filter = ['is_active']
@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ['id','title','subject','batch','assign_teacher']
    # prepopulated_fields = {'title':('name',)}
admin.site.register(Batch)
@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'price', 'seats', 'is_published', 'created_at']
    list_filter = ['is_published']
    search_fields = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['student', 'course', 'batch', 'status', 'created_at']
    list_filter = ['status', 'course', 'batch']
    search_fields = ['student__name', 'student__email', 'course__name']
    actions = ['approve_enrollments']

    @admin.action(description='Approve selected enrollments')
    def approve_enrollments(self, request, queryset):
        updated = 0
        for enrollment in queryset.select_related('student', 'course', 'batch'):
            batch = enrollment.batch or enrollment.course.batch.filter(is_active=True).first()
            if not batch or not batch.is_active:
                continue
            enrollment.batch = batch
            enrollment.status = Enrollment.Status.APPROVED
            if not enrollment.approved_at:
                enrollment.approved_at = timezone.now()
            enrollment.save(update_fields=['batch', 'status', 'approved_at'])
            if batch and enrollment.student.batch_id != batch.id:
                enrollment.student.batch = batch
                enrollment.student.save(update_fields=['batch'])
            updated += 1
        self.message_user(request, f'{updated} enrollment(s) approved.')

    def save_model(self, request, obj, form, change):
        if obj.status == Enrollment.Status.APPROVED:
            if not obj.approved_at:
                obj.approved_at = timezone.now()
            if not obj.batch:
                obj.batch = obj.course.batch.filter(is_active=True).first()
            if obj.batch and not obj.batch.is_active:
                raise ValueError(f'{obj.batch.name} is inactive and cannot receive new enrollments.')
            if obj.batch and obj.student.batch_id != obj.batch.id:
                obj.student.batch = obj.batch
                obj.student.save(update_fields=['batch'])
        super().save_model(request, obj, form, change)
# admin.site.register(AuthUser)
@admin.register(AuthUser)
class AuthUserAdmin(admin.ModelAdmin):
    list_display = ['name','batch','email']
admin.site.register(BatchSubject)

@admin.register(Result)
class ResultAdmin(admin.ModelAdmin):
    list_display = ['student','task', 'marks']

admin.site.register(TaskIssu)
@admin.register(TaskSubmissions)
class TaskSubmissionsAdmin(admin.ModelAdmin):
    list_display = ('id', 'student', 'task', 'submited_at')
    list_filter = ('task', 'submited_at')
    search_fields = ('student__name', 'task__title')
@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ('title','resource_type')

@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    list_display = ['author','title','category','status']
admin.site.register(BlogLike)
admin.site.register(BlogComment)
admin.site.register(BlogCategory)


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ['id', 'student', 'course', 'batch', 'billing_month', 'amount', 'paid_amount', 'status']
    list_filter = ['status', 'billing_month']
    search_fields = ['student__name', 'student__email', 'course__name']