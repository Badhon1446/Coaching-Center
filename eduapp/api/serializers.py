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