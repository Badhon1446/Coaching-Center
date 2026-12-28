# Admin Portal Progress

Branch: `feature/admin-portal`

## Done Steps
- **Step 1: Blog API security fix**
  - Updated `eduapp/api/views.py` and `eduapp/api/serializers.py`; added tests in `eduapp/tests/test_blog_api.py`.
- **Step 2: Portal base**
  - Added `admin_required` to `eduapp/views/decorators.py`, updated `eduapp/views/auth.py`, mounted `/manage/` (`manage` namespace), created `templates/layouts/admin.html` and `templates/admin_portal/dashboard.html`, added tests in `eduapp/tests/test_admin_portal.py`.
- **Step 3: Courses**
  - Added `courses_list`, `course_update_fee`, `course_toggle_published`, and `course_update` in `eduapp/views/admin_portal.py` and routes in `eduapp/urls/admin_portal.py`.
  - Created `templates/admin_portal/courses.html` with inline fee editing (Enter or Save, whole numbers >= 0 only, restores old value on error, shows "Saved"), instant published toggle, and modal editing for seats & linked batches.
  - Added `Courses` link to `templates/layouts/admin.html` sidebar.
  - Added `AdminCoursesTests` in `eduapp/tests/test_admin_portal.py`.
  - All 27 tests pass (`manage.py test`) and CSS rebuilt.

## Next Step
- **Step 4: Teachers** (list, add teacher, batch toggle chips with Undo).

## Important Decisions
- `BlogPostViewSet` and `BlogCommentViewSet` filter drafts out in `get_queryset()` so non-owners receive `404` on hidden drafts rather than leaking existence.
- Superusers without a `Teacher` profile can edit/delete any post or comment, but cannot create `BlogPost` records via the API because `BlogPost.author` requires a `Teacher` instance.
- `dashboard()` checks `request.user.is_superuser` before `is_teacher` so superusers always land on `/manage/`, while `/admin/` remains untouched.
- Sidebar and dashboard cards only link to built pages so every commit leaves the app usable without dead links.
- Course fee and seats are validated server-side with `^\d+$` (whole numbers >= 0) as well as client-side; AJAX endpoints return `old_price` on error so the UI restores the previous fee cleanly.
