# Admin Portal Progress

Branch: `feature/admin-portal`

## Done Steps
- **Step 1: Blog API security fix**
  - Updated `eduapp/api/views.py` with `IsBlogPostOwnerOrTeacherCreate` and `IsCommentOwnerOrSuperuser`:
    - Only teachers can create `BlogPost` records.
    - Only the post/comment owner or a superuser can edit/delete posts and comments.
    - Draft posts (and comments on draft posts) are hidden from everyone except the post author and superusers.
  - Updated `eduapp/api/serializers.py` (`CommentSerializers`) to reject comments on draft posts and validate parent comment belongs to the same active post.
  - Added API security tests in `eduapp/tests/test_blog_api.py`.
  - All 17 tests pass (`manage.py test`).

## Next Step
- **Step 2: Portal base** (`admin_required`, `/manage/`, layout, redirect, plain Dashboard with Students, Teachers, Active batches cards).

## Important Decisions
- `BlogPostViewSet` and `BlogCommentViewSet` filter drafts out in `get_queryset()` so non-owners receive `404` on hidden drafts rather than leaking existence.
- Superusers without a `Teacher` profile can edit/delete any post or comment, but cannot create `BlogPost` records via the API because `BlogPost.author` requires a `Teacher` instance and the spec restricts creation to teachers.
