from django.db import migrations
from django.utils.text import slugify


def populate_course_slugs_and_enrollments(apps, schema_editor):
    AuthUser = apps.get_model('eduapp', 'AuthUser')
    Course = apps.get_model('eduapp', 'Course')
    Enrollment = apps.get_model('eduapp', 'Enrollment')

    used_slugs = set(Course.objects.exclude(slug='').values_list('slug', flat=True))
    for course in Course.objects.all().order_by('id'):
        if not course.slug:
            base = slugify(course.name) or f'course-{course.pk}'
            slug = base
            idx = 1
            while slug in used_slugs:
                slug = f'{base}-{idx}'
                idx += 1
            course.slug = slug
            if not course.short_description and course.descriptions:
                course.short_description = course.descriptions
            course.save(update_fields=['slug', 'short_description'])
            used_slugs.add(slug)

    for student in AuthUser.objects.filter(batch__isnull=False).select_related('batch'):
        batch = student.batch
        course = Course.objects.filter(batch=batch).first()
        if course is None:
            fallback_slug = f'batch-{batch.pk}-course'
            course, _ = Course.objects.get_or_create(
                slug=fallback_slug,
                defaults={
                    'name': batch.name,
                    'seats': batch.seat,
                    'short_description': f'Enrolled course for {batch.name}',
                    'descriptions': f'Enrolled course for {batch.name}',
                    'details': f'Automatically created during migration for batch {batch.name}.',
                    'price': 0,
                    'is_published': False,
                },
            )
            course.batch.add(batch)
            used_slugs.add(fallback_slug)

        Enrollment.objects.get_or_create(
            student=student,
            course=course,
            defaults={
                'batch': batch,
                'status': 'approved',
            },
        )


def reverse_enrollments_to_student_batch(apps, schema_editor):
    Enrollment = apps.get_model('eduapp', 'Enrollment')
    for enrollment in Enrollment.objects.filter(status='approved', batch__isnull=False).select_related('student', 'batch'):
        if enrollment.student.batch_id is None:
            enrollment.student.batch = enrollment.batch
            enrollment.student.save(update_fields=['batch'])


class Migration(migrations.Migration):

    dependencies = [
        ('eduapp', '0011_course_fields_and_enrollment'),
    ]

    operations = [
        migrations.RunPython(
            populate_course_slugs_and_enrollments,
            reverse_code=reverse_enrollments_to_student_batch,
        ),
    ]
