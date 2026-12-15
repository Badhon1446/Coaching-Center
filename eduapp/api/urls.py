# urls.py
from rest_framework.routers import DefaultRouter
from .views import BlogCommentViewSet, BlogPostViewSet
router = DefaultRouter()
router.register('posts', BlogPostViewSet)
router.register('comments', BlogCommentViewSet)

urlpatterns = router.urls