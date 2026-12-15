from rest_framework import viewsets, permissions
from ..models import BlogPost, BlogComment
from .serializers import PostSerializers, CommentSerializers


class BlogPostViewSet(viewsets.ModelViewSet):
    queryset = BlogPost.objects.all()
    serializer_class = PostSerializers
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(author=self.request.user.teacher)


class BlogCommentViewSet(viewsets.ModelViewSet):
    queryset = BlogComment.objects.filter(is_active=True)
    serializer_class = CommentSerializers
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)