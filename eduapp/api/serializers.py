from rest_framework import serializers
from ..models import BlogPost, BlogComment


class PostSerializers(serializers.ModelSerializer):
    class Meta:
        model = BlogPost
        fields = '__all__'
        read_only_fields = ['author', 'slug', 'published_at', 'created_at', 'updated_at']


class CommentSerializers(serializers.ModelSerializer):
    class Meta:
        model = BlogComment
        fields = ['id', 'post', 'parent', 'content', 'is_active', 'created_at']
        read_only_fields = ['id', 'is_active', 'created_at']

    def validate(self, attrs):
        post = attrs.get('post') or getattr(self.instance, 'post', None)
        parent = attrs.get('parent')
        if post and post.status != BlogPost.Status.PUBLISHED:
            raise serializers.ValidationError({'post': 'Comments are disabled for draft posts.'})
        if parent is not None:
            if not parent.is_active:
                raise serializers.ValidationError({'parent': 'Parent comment is not active.'})
            if post and parent.post_id != post.id:
                raise serializers.ValidationError({'parent': 'Parent comment must belong to the same post.'})
        return attrs