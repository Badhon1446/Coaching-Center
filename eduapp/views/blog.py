from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from eduapp.form import BlogCommentForm, BlogPostForm
from eduapp.models import BlogComment, BlogLike, BlogPost
from eduapp.views.decorators import teacher_required


@teacher_required
def teacher_blog_list(request):
    posts = (
        BlogPost.objects.filter(author=request.user.teacher)
        .select_related('category')
        .order_by('-created_at')
    )
    return render(request, 'teacher/blog/list.html', {'posts': posts})


@teacher_required
def blog_create(request):
    teacher = request.user.teacher

    if request.method == 'POST':
        form = BlogPostForm(request.POST, request.FILES)
        if form.is_valid():
            post = form.save(commit=False)
            post.author = teacher
            post.save()
            messages.success(request, 'Your post has been created successfully!')
            return redirect('blog_detail', slug=post.slug)
    else:
        form = BlogPostForm()

    return render(request, 'teacher/blog/create.html', {
        'form': form,
        'page_title': 'Create New Post',
    })


@teacher_required
def blog_edit(request, slug):
    post = get_object_or_404(BlogPost, slug=slug)
    teacher = request.user.teacher

    if post.author_id != teacher.id and not request.user.is_superuser:
        messages.error(request, 'You cannot edit this post.')
        return redirect('home')

    if request.method == 'POST':
        form = BlogPostForm(request.POST, request.FILES, instance=post)
        if form.is_valid():
            form.save()
            messages.success(request, 'Post updated successfully!')
            return redirect('blog_detail', slug=post.slug)
    else:
        form = BlogPostForm(instance=post)

    return render(request, 'teacher/blog/edit.html', {
        'form': form,
        'post': post,
        'page_title': 'Edit Post',
    })


@teacher_required
def blog_delete(request, slug):
    post = get_object_or_404(BlogPost, slug=slug)
    teacher = request.user.teacher

    if post.author_id != teacher.id and not request.user.is_superuser:
        messages.error(request, 'You cannot delete this post.')
        return redirect('home')

    if request.method == 'POST':
        post.delete()
        messages.success(request, 'Post deleted successfully!')
        return redirect('teacher:blog')

    return render(request, 'teacher/blog/delete.html', {'post': post})


@login_required
@require_POST
def blog_like(request, slug):
    post = get_object_or_404(BlogPost, slug=slug, status=BlogPost.Status.PUBLISHED)
    like, created = BlogLike.objects.get_or_create(post=post, user=request.user)
    if not created:
        like.delete()
    return redirect('blog_detail', slug=slug)


@login_required
@require_POST
def blog_reply(request, slug, comment_id):
    post = get_object_or_404(BlogPost, slug=slug, status=BlogPost.Status.PUBLISHED)
    parent_comment = get_object_or_404(
        BlogComment, id=comment_id, post=post, is_active=True, parent__isnull=True
    )
    form = BlogCommentForm(request.POST)

    if form.is_valid():
        reply = form.save(commit=False)
        reply.post = post
        reply.user = request.user
        reply.parent = parent_comment
        reply.save()
        messages.success(request, 'Reply added successfully!')
    else:
        messages.error(request, 'Please enter a valid reply.')
    return redirect('blog_detail', slug=slug)
