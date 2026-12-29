from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render

from eduapp.form import BlogCommentForm
from eduapp.models import BlogCategory, BlogComment, BlogLike, BlogPost, Course, Enrollment


def home(request):
    search_query = (request.GET.get('q') or '').strip()
    category_slug = (request.GET.get('category') or '').strip()

    courses = Course.objects.filter(is_published=True).prefetch_related('batch').order_by('-created_at')
    if search_query:
        courses = courses.filter(
            Q(name__icontains=search_query)
            | Q(short_description__icontains=search_query)
            | Q(descriptions__icontains=search_query)
            | Q(details__icontains=search_query)
        )

    active_comments = BlogComment.objects.filter(is_active=True).select_related('user')
    posts = BlogPost.objects.select_related('author__user', 'category').prefetch_related(
        Prefetch('comments', queryset=active_comments, to_attr='active_comments')
    ).annotate(
        likes_count=Count('likes', distinct=True),
        comments_count=Count('comments', filter=Q(comments__is_active=True), distinct=True),
    ).order_by('-published_at', '-id')

    teacher = request.user.teacher if (request.user.is_authenticated and request.user.is_teacher) else None
    if teacher:
        posts = posts.filter(Q(status=BlogPost.Status.PUBLISHED) | Q(author=teacher))
    else:
        posts = posts.filter(status=BlogPost.Status.PUBLISHED)

    if category_slug:
        posts = posts.filter(category__slug=category_slug)

    if search_query:
        posts = posts.filter(
            Q(title__icontains=search_query)
            | Q(content__icontains=search_query)
            | Q(excerpt__icontains=search_query)
        )

    paginator = Paginator(posts, 6)
    page_obj = paginator.get_page(request.GET.get('page'))
    categories = BlogCategory.objects.all()

    params = {}
    if search_query:
        params['q'] = search_query
    if category_slug:
        params['category'] = category_slug
    query_params = urlencode(params)

    return render(request, 'public/home.html', {
        'courses': courses,
        'posts': page_obj,
        'page_obj': page_obj,
        'categories': categories,
        'selected_category': category_slug,
        'search_query': search_query,
        'query_params': query_params,
    })


def course_detail(request, slug):
    course = get_object_or_404(
        Course.objects.prefetch_related('batch'),
        slug=slug,
        is_published=True,
    )
    enrollment = None
    if request.user.is_authenticated and not request.user.is_teacher:
        enrollment = Enrollment.objects.filter(student=request.user, course=course).select_related('batch').first()

    all_batches = list(course.batch.all())
    active_batches = [b for b in all_batches if b.is_active]
    has_only_inactive_batches = bool(all_batches) and not active_batches

    return render(request, 'public/course_detail.html', {
        'course': course,
        'enrollment': enrollment,
        'active_batches': active_batches,
        'has_only_inactive_batches': has_only_inactive_batches,
    })


def blog_detail(request, slug):
    post = get_object_or_404(BlogPost.objects.select_related('author__user', 'category'), slug=slug)
    teacher = request.user.teacher if (request.user.is_authenticated and request.user.is_teacher) else None

    if post.status != BlogPost.Status.PUBLISHED:
        if not request.user.is_authenticated or (
            not request.user.is_superuser and (not teacher or post.author_id != teacher.id)
        ):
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
        if not request.user.is_authenticated:
            return redirect(f"/login/?next={request.path}")
        if post.status != BlogPost.Status.PUBLISHED:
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
