# Admin Portal Progress

Branch: `feature/admin-portal`

## Done Steps
- **Step 1: Blog API security fix**
  - Updated `eduapp/api/views.py` and `eduapp/api/serializers.py`; added tests in `eduapp/tests/test_blog_api.py`.
- **Step 2: Portal base**
  - Added `admin_required` to `eduapp/views/decorators.py`, updated `eduapp/views/auth.py`, mounted `/manage/` (`manage` namespace), created `templates/layouts/admin.html` and `templates/admin_portal/dashboard.html`, added tests in `eduapp/tests/test_admin_portal.py`.
- **Step 3: Courses**
  - Added `courses_list`, `course_update_fee`, `course_toggle_published`, `course_update`, and `templates/admin_portal/courses.html`; added `AdminCoursesTests`.
- **Step 4: Teachers**
  - Added `teachers_list`, `teacher_add`, and `teacher_toggle_batch` in `eduapp/views/admin_portal.py` and routes in `eduapp/urls/admin_portal.py`.
  - Created `templates/admin_portal/teachers.html` with teacher cards, clickable batch toggle chips (live update without reload, toast with Undo, confirmation modal when `BatchSubject`/`Task` records depend on that teacher+batch), and Add Teacher modal (pick existing user or create new user + designation).
  - Added `Teachers` sidebar link in `templates/layouts/admin.html` and linked the `Teachers` card in `templates/admin_portal/dashboard.html`.
  - Added `AdminTeachersTests` in `eduapp/tests/test_admin_portal.py`.
  - All 31 tests pass (`manage.py test`) and CSS rebuilt.

## Next Step
- **Step 5: Batches** (shared seat logic, batch table, student list, full warnings).

## Important Decisions
- `BlogPostViewSet` and `BlogCommentViewSet` filter drafts out in `get_queryset()` so non-owners receive `404` on hidden drafts rather than leaking existence.
- Superusers without a `Teacher` profile can edit/delete any post or comment, but cannot create `BlogPost` records via the API because `BlogPost.author` requires a `Teacher` instance.
- `dashboard()` checks `request.user.is_superuser` before `is_teacher` so superusers always land on `/manage/`, while `/admin/` remains untouched.
- Sidebar and dashboard cards only link to built pages so every commit leaves the app usable without dead links.
- Course fee and seats are validated server-side with `^\d+$` (whole numbers >= 0); AJAX endpoints return `old_price` on error.
- `teacher_toggle_batch` checks `BatchSubject` and `Task` dependencies on the server and returns HTTP `409` (`needs_confirm: true`) unless `confirmed=1` is passed; supports explicit `action` (`assign`/`remove`) so Undo is idempotent.
