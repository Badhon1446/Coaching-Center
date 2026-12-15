from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('eduapp', '0012_populate_course_slugs_and_enrollments'),
    ]

    operations = [
        migrations.AlterField(
            model_name='course',
            name='slug',
            field=models.SlugField(blank=True, max_length=180, unique=True),
        ),
    ]
