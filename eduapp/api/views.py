from django.db.models import Q
from rest_framework import permissions, viewsets

from ..models import BlogComment, BlogPost
from .serializers import CommentSerializers, PostSerializers


class IsBlogPostOwnerOrTeacherCreate(permissions.BasePermission):
    """Allow reads for anyone, creation for teachers, and edits/deletes for owner or superuser."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        if not request.user or not request.user.is_authenticated:
            return False
        if view.action == 'create' or request.method == 'POST':
            return request.user.is_teacher
        return True

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.is_superuser or (
            request.user.is_teacher and obj.author.user_id == request.user.id
        )


class IsCommentOwnerOrSuperuser(permissions.BasePermission):
    """Allow reads for anyone, creation for authenticated users, and edits/deletes for owner or superuser."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_superuser or obj.user_id == request.user.id)
        )


class BlogPostViewSet(viewsets.ModelViewSet):
    queryset = BlogPost.objects.all()
    serializer_class = PostSerializers
    permission_classes = [IsBlogPostOwnerOrTeacherCreate]

    def get_queryset(self):
        qs = BlogPost.objects.select_related('author__user', 'category')
        user = self.request.user
        if user.is_authenticated and user.is_superuser:
            return qs
        if user.is_authenticated and user.is_teacher:
            return qs.filter(Q(status=BlogPost.Status.PUBLISHED) | Q(author=user.teacher))
        return qs.filter(status=BlogPost.Status.PUBLISHED)

    def perform_create(self, serializer):
        serializer.save(author=self.request.user.teacher)


class BlogCommentViewSet(viewsets.ModelViewSet):
    queryset = BlogComment.objects.filter(is_active=True)
    serializer_class = CommentSerializers
    permission_classes = [IsCommentOwnerOrSuperuser]

    def get_queryset(self):
        qs = BlogComment.objects.filter(is_active=True).select_related('post', 'post__author', 'user')
        user = self.request.user
        if user.is_authenticated and user.is_superuser:
            return qs
        if user.is_authenticated and user.is_teacher:
            return qs.filter(Q(post__status=BlogPost.Status.PUBLISHED) | Q(post__author=user.teacher))
        return qs.filter(post__status=BlogPost.Status.PUBLISHED)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)