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
  - Added `teachers_list`, `teacher_add`, `teacher_toggle_batch`, and `templates/admin_portal/teachers.html`; added `AdminTeachersTests`.
- **Step 5: Batches**
  - Created `eduapp/services/__init__.py` and `eduapp/services/billing.py` with `total_approved_students_count`, `get_batch_enrolled_count`, `compute_seat_info`, `get_batch_seat_info`, and `get_batch_summaries` (aggregated without N+1 queries).
  - Updated `Batch.student_count()` in `eduapp/models.py` to count distinct students with `Enrollment.status == 'approved'` instead of `AuthUser.batch`.
  - Added `batches_list` and `batch_detail` in `eduapp/views/admin_portal.py` and routes in `eduapp/urls/admin_portal.py`.
  - Created `templates/admin_portal/batches.html` (courses, teachers, enrolled/seat progress bar, free seats, Full/Nearly full warnings, clickable rows) and `templates/admin_portal/batch_detail.html` (student list).
  - Added `Batches` link in `templates/layouts/admin.html` and linked the `Active batches` card in `templates/admin_portal/dashboard.html`.
  - Added `AdminBatchesAndSeatLogicTests` in `eduapp/tests/test_admin_portal.py`.
  - All 34 tests pass (`manage.py test`) and CSS rebuilt.

## Next Step
- **Step 6: Enrollments** (approve/reject, `approved_at`, seat check, pending card and badge).

## Important Decisions
- `BlogPostViewSet` and `BlogCommentViewSet` filter drafts out in `get_queryset()` so non-owners receive `404` on hidden drafts rather than leaking existence.
- Superusers without a `Teacher` profile can edit/delete any post or comment, but cannot create `BlogPost` records via the API because `BlogPost.author` requires a `Teacher` instance.
- `dashboard()` checks `request.user.is_superuser` before `is_teacher` so superusers always land on `/manage/`, while `/admin/` remains untouched.
- Sidebar and dashboard cards only link to built pages so every commit leaves the app usable without dead links.
- Course fee and seats are validated server-side with `^\d+$` (whole numbers >= 0); AJAX endpoints return `old_price` on error.
- `teacher_toggle_batch` checks `BatchSubject` and `Task` dependencies on the server and returns HTTP `409` (`needs_confirm: true`) unless `confirmed=1` is passed; supports explicit `action` (`assign`/`remove`) so Undo is idempotent.
- Seat availability uses `free = seat - count`, `is_full = free <= 0`, and `is_nearly_full = (not is_full) and (free <= max(1, seat // 10))`.
- Due columns in Batches are deferred to Step 12 ("Money everywhere") once Invoice/Payment models exist in Step 9.
