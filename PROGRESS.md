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
  - Added `Enrollment.approved_at` with backfill migration `0014_enrollment_approved_at.py`, updated `eduapp/admin.py`, added transactional approve/reject in `billing.py`, added `enrollments_list`, `enrollment_approve`, `enrollment_reject`, sidebar badge (`admin_tags.py`), dashboard card, and `AdminEnrollmentsTests`.
- **Step 7: Students**
  - Added `students_list`, `student_edit`, `student_toggle_active`, and `templates/admin_portal/students.html`; added `AdminStudentsTests`.
- **Step 8: Charts**
  - Added `shift_month`, `current_dhaka_month`, `get_seats_chart_data`, and `get_admissions_last_12_months` in `eduapp/services/billing.py`.
  - Updated `admin_dashboard` and `templates/admin_portal/dashboard.html` with pinned Chart.js (`4.4.7`), `json_script` payloads, **Seats per batch** (horizontal stacked bar), and **Admissions per month** (12-month line) with friendly empty states.
  - Added `AdminDashboardChartsTests` in `eduapp/tests/test_admin_portal.py`.
  - All 43 tests pass (`manage.py test`) and CSS rebuilt.
- **Step 8A: Batch add, edit, remove**
  - Added `get_batch_dependencies` and dependency counts in `get_batch_summaries` (`eduapp/services/billing.py`).
  - Added `batch_add`, `batch_edit`, `batch_delete`, `batch_toggle_active`, and Active/Inactive tab filtering in `eduapp/views/admin_portal.py`, `eduapp/urls/admin_portal.py`, and `templates/admin_portal/batches.html`.
  - Enforced `batch.is_active` across `approve_enrollment`, `enrollments_list`, `enroll_course`, `course_detail`, `enroll_catalog`, `student_dashboard`, and `EnrollmentAdmin`.
  - Added `AdminBatchCrudTests` in `eduapp/tests/test_admin_portal.py`.
- **Step 8B: Teacher remove, and simpler batch assign**
  - Added `Teacher.is_active` (default `True`) with migration `0015_teacher_is_active.py` and updated `AuthUser.is_teacher` so inactive teachers lose teacher access on pages and Blog API endpoints.
  - Added `get_teacher_history_counts` (`eduapp/services/billing.py`), `teacher_remove`, `teacher_restore`, Active/Inactive tabs, and batch multi-select on `teacher_add` (`eduapp/views/admin_portal.py`, `eduapp/urls/admin_portal.py`).
  - Redesigned `templates/admin_portal/teachers.html` cards to show only assigned active batch chips with remove `(x)`, `+ Assign batch (N available)` popover with teacher & seat counts, top active/unassigned batch summary, instant JS count updates across assign/remove/Undo, and the Remove confirm modal.
  - Added `AdminTeacherLifecycleTests` in `eduapp/tests/test_admin_portal.py`.
- **Step 8C: Footer on all admin pages**
  - Added the admin footer in `templates/layouts/admin.html` inside the content column, anchored to the bottom on short pages, with `© {year} SUN-DIAL Coaching Center · Admin Panel` and a `Public Home` link.
  - Added `AdminFooterTests` in `eduapp/tests/test_admin_portal.py`.
- **Step 9: Invoices**
  - Added `Invoice` model (`Unpaid`, `Partial`, `Paid`, unique per `(enrollment, billing_month)`) with migration `0016_invoice.py` and registered `InvoiceAdmin` in `eduapp/admin.py`.
  - Added `generate_monthly_invoices` in `eduapp/services/billing.py` to generate monthly tuition invoices idempotently for active approved enrollments without altering past invoices when fees change.
  - Added `payments_list`, `generate_invoices`, `manage:payments` sidebar link, and `templates/admin_portal/payments.html` with `"Generate this month's invoices"`, filters, and totals.
  - Added `AdminInvoicesTests` in `eduapp/tests/test_admin_portal.py`.

## Next Step
- **Step 10: Payments** (entry, recent list, void).

## Important Decisions
- `BlogPostViewSet` and `BlogCommentViewSet` filter drafts out in `get_queryset()` so non-owners receive `404` on hidden drafts rather than leaking existence.
- Superusers without a `Teacher` profile can edit/delete any post or comment, but cannot create `BlogPost` records via the API because `BlogPost.author` requires a `Teacher` instance.
- `dashboard()` checks `request.user.is_superuser` before `is_teacher` so superusers always land on `/manage/`, while `/admin/` remains untouched.
- Sidebar and dashboard cards only link to built pages so every commit leaves the app usable without dead links.
- Course fee and seats are validated server-side with `^\d+$` (whole numbers >= 0); AJAX endpoints return `old_price` on error.
- `teacher_toggle_batch` checks `BatchSubject` and `Task` dependencies on the server and returns HTTP `409` (`needs_confirm: true`) unless `confirmed=1` is passed; supports explicit `action` (`assign`/`remove`) so Undo is idempotent.
- Seat availability uses `free = seat - count`, `is_full = free <= 0`, and `is_nearly_full = (not is_full) and (free <= max(1, seat // 10))`.
- Enrollment approval locks both `Enrollment` and `Batch` inside `transaction.atomic()`, checks linked course + free seats, sets `approved_at`, and updates `student.batch`.
- Students page lists non-teacher/non-superuser `AuthUser` records, filters batches strictly by approved `Enrollment` rows, and only allows editing contact details or toggling `is_active` (never deletes).
- Monthly chart bucketing converts `approved_at` to `Asia/Dhaka` in Python from a single indexed query so it works identically on SQLite and MySQL without requiring MySQL timezone tables.
- Money charts (income and Paid/Partial/Unpaid) and due columns are deferred to Step 12 ("Money everywhere").
- Batch removal checks `Enrollment`, `Task`, `Resource`, `BatchSubject`, and `AuthUser.batch` links on the server inside `transaction.atomic()`; linked batches cannot be deleted and instead offer deactivation (`is_active=False`), while inactive batches reject enrollments everywhere (public enroll, approval service, and Django admin).
- Teacher removal deletes only the `Teacher` profile (keeping `AuthUser`) when `BatchSubject`, `Task`, `Result`, and `BlogPost` counts are all 0; otherwise sets `Teacher.is_active=False` and clears batch assignments while preserving all history. Inactive teachers are blocked via `AuthUser.is_teacher` and excluded from dashboard counts and assign lists.
- `Invoice` snapshots `course.price` at generation time (`due_date` 10th of `billing_month`, 0-fee invoices marked `Paid` immediately) and enforces a unique constraint on `(enrollment, billing_month)` so `"Generate this month's invoices"` is idempotent.
