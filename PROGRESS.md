# Admin Portal Progress

Branch: `feature/admin-portal`

## Done Steps
- **Step 1: Blog API security fix**
  - Updated `eduapp/api/views.py` with `IsBlogPostOwnerOrTeacherCreate` and `IsCommentOwnerOrSuperuser`.
  - Updated `eduapp/api/serializers.py` (`CommentSerializers`) to reject comments on draft posts and validate parent comments.
  - Added API security tests in `eduapp/tests/test_blog_api.py`.
- **Step 2: Portal base**
  - Added `admin_required` (superuser-only) to `eduapp/views/decorators.py`.
  - Updated `eduapp/views/auth.py` (`dashboard`) to redirect superusers to `manage:dashboard`.
  - Created `eduapp/views/admin_portal.py` and `eduapp/urls/admin_portal.py`, mounted at `/manage/` with namespace `manage` in `eduapp/urls/__init__.py`.
  - Created `templates/layouts/admin.html` (matching `teacher.html` layout with only built links: Dashboard, Public Home, Logout) and `templates/admin_portal/dashboard.html` (Students, Teachers, Active batches cards).
  - Added tests in `eduapp/tests/test_admin_portal.py`.
  - All 23 tests pass (`manage.py test`) and CSS rebuilt.

## Next Step
- **Step 3: Courses** (list and inline fee edit, plus published toggle, seats, and linked batches per Section 5).

## Important Decisions
- `BlogPostViewSet` and `BlogCommentViewSet` filter drafts out in `get_queryset()` so non-owners receive `404` on hidden drafts rather than leaking existence.
- Superusers without a `Teacher` profile can edit/delete any post or comment, but cannot create `BlogPost` records via the API because `BlogPost.author` requires a `Teacher` instance.
- `dashboard()` checks `request.user.is_superuser` before `is_teacher` so superusers always land on `/manage/`, while `/admin/` remains untouched.
- Sidebar and dashboard cards only link to built pages so every commit leaves the app usable without dead links.
