from django import template

from eduapp.models import Enrollment

register = template.Library()


@register.simple_tag
def get_pending_enrollments_count():
    return Enrollment.objects.filter(status=Enrollment.Status.PENDING).count()
