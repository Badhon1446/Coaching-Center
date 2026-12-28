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
  - Created `eduapp/services/billing.py`, updated `Batch.student_count()`, added `batches_list`, `batch_detail`, and batch templates; added `AdminBatchesAndSeatLogicTests`.
- **Step 6: Enrollments**
  - Added `Enrollment.approved_at` in `eduapp/models.py` and migration `eduapp/migrations/0014_enrollment_approved_at.py` with `RunPython` backfill from `created_at` for existing approved rows.
  - Updated `eduapp/admin.py` (`EnrollmentAdmin`) so Django Admin approvals also populate `approved_at`.
  - Added `get_batch_free_seats_map`, `approve_enrollment`, and `reject_enrollment` in `eduapp/services/billing.py` (using `transaction.atomic()` + `select_for_update()` seat check, setting `status`, `batch`, `approved_at`, and `student.batch`).
  - Added `enrollments_list`, `enrollment_approve`, and `enrollment_reject` in `eduapp/views/admin_portal.py` and routes in `eduapp/urls/admin_portal.py`.
  - Added `eduapp/templatetags/admin_tags.py` (`get_pending_enrollments_count`) and wired the sidebar pending badge in `templates/layouts/admin.html`, the **Pending enrollments** card in `templates/admin_portal/dashboard.html`, and `templates/admin_portal/enrollments.html` (Pending/Approved/Rejected tabs, course-scoped batch dropdown with first free batch preselected).
  - Added `AdminEnrollmentsTests` in `eduapp/tests/test_admin_portal.py`.
  - All 38 tests pass (`manage.py test`) and CSS rebuilt.

## Next Step
- **Step 7: Students** (search, filter, edit, activate/deactivate).

## Important Decisions
- `BlogPostViewSet` and `BlogCommentViewSet` filter drafts out in `get_queryset()` so non-owners receive `404` on hidden drafts rather than leaking existence.
- Superusers without a `Teacher` profile can edit/delete any post or comment, but cannot create `BlogPost` records via the API because `BlogPost.author` requires a `Teacher` instance.
- `dashboard()` checks `request.user.is_superuser` before `is_teacher` so superusers always land on `/manage/`, while `/admin/` remains untouched.
- Sidebar and dashboard cards only link to built pages so every commit leaves the app usable without dead links.
- Course fee and seats are validated server-side with `^\d+$` (whole numbers >= 0); AJAX endpoints return `old_price` on error.
- `teacher_toggle_batch` checks `BatchSubject` and `Task` dependencies on the server and returns HTTP `409` (`needs_confirm: true`) unless `confirmed=1` is passed; supports explicit `action` (`assign`/`remove`) so Undo is idempotent.
- Seat availability uses `free = seat - count`, `is_full = free <= 0`, and `is_nearly_full = (not is_full) and (free <= max(1, seat // 10))`.
- Enrollment approval locks both the `Enrollment` and `Batch` rows inside `transaction.atomic()`, verifies the batch belongs to the course and `free_seats > 0`, sets `approved_at`, and updates `student.batch` for teacher portal compatibility.
- Due columns in Batches are deferred to Step 12 ("Money everywhere") once Invoice/Payment models exist in Step 9.
