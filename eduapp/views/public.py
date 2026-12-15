from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render

from eduapp.form import BlogCommentForm
from eduapp.models import BlogCategory, BlogComment, BlogLike, BlogPost


def home(request):
    active_comments = BlogComment.objects.filter(is_active=True).select_related('user')
    posts = BlogPost.objects.select_related('author__user', 'category').prefetch_related(
        Prefetch('comments', queryset=active_comments, to_attr='active_comments')
    ).annotate(
        likes_count=Count('likes', distinct=True),
        comments_count=Count('comments', filter=Q(comments__is_active=True), distinct=True),
    ).order_by('-id')

    teacher = getattr(request.user, 'teacher', None) if request.user.is_authenticated else None

    if teacher:
        posts = posts.filter(Q(status='published') | Q(author=teacher))
    else:
        posts = posts.filter(status='published')

    category_slug = request.GET.get('category')
    if category_slug:
        posts = posts.filter(category__slug=category_slug)

    search_query = request.GET.get('q')
    if search_query:
        posts = posts.filter(
            Q(title__icontains=search_query)
            | Q(content__icontains=search_query)
            | Q(excerpt__icontains=search_query)
        )

    paginator = Paginator(posts, 15)
    page_obj = paginator.get_page(request.GET.get('page'))
    categories = BlogCategory.objects.all()

    return render(request, 'public/home.html', {
        'posts': page_obj,
        'page_obj': page_obj,
        'categories': categories,
        'selected_category': category_slug,
        'search_query': search_query,
    })


@login_required
def blog_detail(request, slug):
    post = get_object_or_404(BlogPost.objects.select_related('author__user', 'category'), slug=slug)
    teacher = getattr(request.user, 'teacher', None) if request.user.is_authenticated else None

    if post.status != 'published':
        if not request.user.is_superuser and (not teacher or post.author_id != teacher.id):
            messages.error(request, 'This post is not available.')
            return redirect('home')

    comments = post.comments.filter(is_active=True, parent__isnull=True).select_related('user').prefetch_related(
        'replies__user'
    )
    liked = False
    if request.user.is_authenticated:
        liked = BlogLike.objects.filter(post=post, user=request.user).exists()
    comment_form = BlogCommentForm()

    if request.method == 'POST':
        if post.status != 'published':
            messages.error(request, 'Comments are disabled for draft posts.')
            return redirect('blog_detail', slug=post.slug)

        comment_form = BlogCommentForm(request.POST)
        if comment_form.is_valid():
            comment = comment_form.save(commit=False)
            comment.post = post
            comment.user = request.user
            comment.save()
            messages.success(request, 'Comment added successfully!')
            return redirect('blog_detail', slug=post.slug)

    return render(request, 'public/post_detail.html', {
        'post': post,
        'comments': comments,
        'comment_form': comment_form,
        'liked': liked,
        'total_likes': post.likes.count(),
        'total_comments': post.comments.filter(is_active=True).count(),
    })
