# BUGS.md — Expense Tracker Audit & Fixes

## Summary

| Metric | Count / Scope |
| --- | --- |
| Total unique bug IDs | **9** (`BUG-001` through `BUG-009`) |
| API verification categories | **6** (`BUG-001`, `BUG-002`, `BUG-004/API`, `BUG-005/API`, `BUG-007`, `BUG-008`) |
| Frontend / build verification categories | **5** (`BUG-003`, `BUG-004/UI`, `BUG-005/UI`, `BUG-006`, `BUG-009`) |
| Cross-layer overlap note | `BUG-004` and `BUG-005` each span both API and UI aspects; they are tracked under both verification categories above but are **not** counted twice toward the 9 unique bugs (`6 + 5 - 2 = 9`). |

### Live Environment Verification Status

- **MySQL Service (`MySQL80`):** Running (`PASS`)
- **Database & Schema (`expense_tracker`):** Database and tables (`category`, `expense`) initialized (`PASS`)
- **Flask Backend (`http://127.0.0.1:5001`):** Starts cleanly on port `5001` (`PASS`)
- **Live Read Endpoints:**
  - `GET /api/categories` → HTTP `200` (`PASS`)
  - `GET /api/expenses` → HTTP `200` (`PASS`)
  - `GET /api/reports/monthly` → HTTP `200` (`PASS`)
  - `GET /api/reports/monthly-trend` → HTTP `200` (`PASS`)
- **Frontend Dev Server (`http://localhost:5173`):** React dashboard loads cleanly (`PASS`)
- **Verified Manual Browser Workflows (`PASS`):**
  - Created `Food` category (`PASS`).
  - Added ₹100 and ₹200 expenses; category chart and monthly trend chart both displayed ₹300 (`PASS`).
  - Deleted the ₹100 expense; remaining expense updated to ₹200 (`PASS`).
  - Added 10 additional ₹10 expenses (11 active expenses total) and verified pagination: Page 1 displayed 10 records, Page 2 displayed the remaining 1 record (`Dinner` with ₹200), and pagination controls behaved correctly (`PASS`).
- **Pending Interactive Browser Checks (`NOT RUN`):** Mobile responsiveness (`<= 640px`), invalid input validation in the browser UI, duplicate category handling in the browser UI, category deletion in the browser UI, `Sum on this page` numeric display check, and DevTools console inspection remain **NOT RUN / PENDING**.

> **Verification Scope Note:** Automated backend regression tests run via Flask's `test_client()` against an isolated in-memory SQLite database (`PRAGMA foreign_keys=ON`). Frontend code changes are verified via `npm run build` (`vite build`) and live manual browser testing of core workflows at `http://localhost:5173`. Remaining browser checks are listed in the [Manual Browser Verification Checklist](#manual-browser-verification-checklist) below.

---

## Reproduced & Verified Bugs (Backend / API)

## BUG-001: Incorrect pagination offset skips first page of expenses

**Status:** VERIFIED

**Severity:** Critical

**Affected area:** Backend

**Affected file:** `backend/app.py`

**Line reference:** Line 55 (original)

**Problem description:**
`GET /api/expenses` calculates the SQL query offset as `page * per_page` instead of `(page - 1) * per_page`.

**Expected behavior:**
Requesting `page=1&per_page=10` should use `offset=0` and return the first 10 expenses; `page=2` should use `offset=10`.

**Actual behavior:**
Requesting `page=1&per_page=10` used `offset=10`, skipping the first 10 records. With 11 total expenses, page 1 returned only 1 item instead of 10.

**Steps to reproduce:**
1. Create a category and 11 expenses via `POST /api/expenses`.
2. Call `GET /api/expenses?page=1&per_page=10`.
3. Observe `len(items) == 1` while `total == 11`.

**Root cause:**
1-based `page` index was multiplied directly by `per_page` (`offset = page * per_page`).

**Solution implemented:**
Changed the calculation to `offset = (page - 1) * per_page` and added validation rejecting non-integer or non-positive `page` / `per_page` query parameters with HTTP `400`.

**Files changed:**
- `backend/app.py`

**Verification:**
Automated regression test `test_expense_pagination_and_soft_delete_filtering` in `backend/tests/test_api.py` creates 11 expenses, verifies page 1 returns 10 items and page 2 returns 1 item, and verifies invalid pagination params return `400`. Live `GET /api/expenses` also returns HTTP `200`.

**Test result:** PASS (Automated API test & live `GET /api/expenses` HTTP 200)

---

## BUG-002: Soft-deleted expenses remain visible in listing and total count

**Status:** VERIFIED

**Severity:** High

**Affected area:** Backend

**Affected file:** `backend/app.py`

**Line reference:** Lines 56–58 (original)

**Problem description:**
`GET /api/expenses` queries `Expense.query` and `Expense.query.count()` without filtering out rows where `is_deleted == 1`.

**Expected behavior:**
Expenses marked `is_deleted = 1` via `DELETE /api/expenses/<id>` should be excluded from both `items` and `total`.

**Actual behavior:**
Deleted expenses continued to appear in `GET /api/expenses` and inflated `total`.

**Steps to reproduce:**
1. Create 11 expenses.
2. Delete one expense via `DELETE /api/expenses/<id>`.
3. Call `GET /api/expenses?page=1&per_page=10`.
4. Observe `total` is still `11` and the deleted expense is still returned.

**Root cause:**
Missing `.filter_by(is_deleted=0)` on the query used for both `total` and `rows`.

**Solution implemented:**
Filtered the base query with `q = Expense.query.filter_by(is_deleted=0)` and computed `total = q.count()` from the filtered query. Also updated `DELETE /api/expenses/<id>` to return `404` if the expense is already soft-deleted.

**Files changed:**
- `backend/app.py`

**Verification:**
Automated regression test `test_expense_pagination_and_soft_delete_filtering` in `backend/tests/test_api.py` deletes an expense and verifies `total` decrements from `11` to `10` and the deleted ID is absent from `items`.

**Test result:** PASS (Automated API test)

---

## BUG-007: Deleting a category with associated expenses causes IntegrityError (500)

**Status:** VERIFIED

**Severity:** Critical

**Affected area:** Backend / Database

**Affected file:** `backend/app.py`, `backend/schema.sql`

**Line reference:** `backend/app.py` lines 41–49 (original), `backend/schema.sql` line 18

**Problem description:**
`DELETE /api/categories/<cid>` soft-deletes associated expenses (`is_deleted = 1`) and then attempts `db.session.delete(c)`. Because `expense.category_id` has a `NOT NULL` foreign key referencing `category(id)` (`ON DELETE RESTRICT`), deleting the parent category fails with an unhandled `IntegrityError` (HTTP `500`).

**Expected behavior:**
Deleting a category with active expenses should be rejected cleanly with HTTP `409 Conflict` to preserve financial history, while deleting a category with no active expenses (even if it has soft-deleted expenses) should succeed cleanly with HTTP `200`.

**Actual behavior:**
Calling `DELETE /api/categories/<cid>` when expenses exist for `cid` raised `sqlalchemy.exc.IntegrityError` and returned HTTP `500`.

**Steps to reproduce:**
1. Create a category and at least one expense in that category.
2. Call `DELETE /api/categories/<cid>`.
3. Observe HTTP `500` and `IntegrityError` in server logs.

**Root cause:**
Soft-deleted expense rows still hold a foreign-key reference to `category.id`, and SQLAlchemy attempted to set `expense.category_id = NULL` or delete the referenced parent row, violating `NOT NULL` and `FOREIGN KEY` constraints.

**Solution implemented:**
Updated `DELETE /api/categories/<cid>` to:
1. Check `Expense.query.filter_by(category_id=cid, is_deleted=0).count()`. If `> 0`, return `409` with `{"error": "Cannot delete category with active expenses"}`.
2. Otherwise, **permanently remove** any already soft-deleted expense rows (`Expense.query.filter_by(category_id=cid, is_deleted=1).delete()`) before deleting the category and committing.

> **Data Retention Clarification:** When a category with no active expenses is deleted, any previously soft-deleted (`is_deleted = 1`) expense rows referencing that category are permanently deleted from the `expense` table to satisfy the non-nullable `FOREIGN KEY (category_id)` constraint without altering the existing schema.

**Files changed:**
- `backend/app.py`

**Verification:**
Automated regression test `test_delete_category_with_active_and_soft_deleted_expenses` in `backend/tests/test_api.py` (with SQLite `PRAGMA foreign_keys=ON`) verifies `409` when active expenses exist and `200` after soft-deleting the expense.

**Test result:** PASS (Automated API test)

---

## BUG-008: Missing input validation allows negative/non-numeric amounts and causes 500 errors

**Status:** VERIFIED

**Severity:** High

**Affected area:** Backend

**Affected file:** `backend/app.py`

**Line reference:** Lines 53–54, 78–108, 119–130 (original)

**Problem description:**
Multiple endpoints lacked input validation:
1. `POST /api/expenses` accepted negative numbers (`-50`), zero (`0`), non-numeric strings (`"abc"`, `"NaN"`), invalid dates, and non-integer `category_id` values. Saving `"abc"` later crashed `GET /api/reports/monthly` with `ValueError` (HTTP `500`).
2. `GET /api/expenses` crashed with `ValueError` (HTTP `500`) on non-integer `page`/`per_page` or invalid offsets on `page <= 0`.
3. `GET /api/reports/monthly` crashed with `ValueError` (HTTP `500`) when `month` was outside `1..12` or `year` was out of range.
4. `POST /api/categories` did not enforce max length (`128`) or case-insensitive duplicate checks.

**Expected behavior:**
All invalid inputs should be rejected with HTTP `400 Bad Request` (or `409 Conflict` for duplicate categories) and a descriptive JSON error message.

**Actual behavior:**
Negative amounts returned `201 Created`; malformed dates, non-numeric `category_id`, and out-of-range `month` values caused unhandled `ValueError` exceptions (HTTP `500`).

**Steps to reproduce:**
1. `POST /api/expenses` with `{"category_id": 1, "amount": "-50", "expense_date": "2026-12-05"}` → returned `201`.
2. `GET /api/reports/monthly?year=2026&month=13` → raised `ValueError`.

**Root cause:**
Direct `int(...)`, `datetime.strptime(...)`, and `date(year, month, 1)` calls without validation or `Decimal` parsing.

**Solution implemented:**
Added `_parse_positive_amount` using `Decimal`, `_sum_amounts` using `Decimal` (preventing float precision drift), and strict date/integer/range checks across `POST /api/expenses`, `GET /api/expenses`, `POST /api/categories`, and `GET /api/reports/monthly`.

**Files changed:**
- `backend/app.py`

**Verification:**
Automated regression tests `test_expense_input_validation`, `test_category_crud_and_duplicates`, and `test_monthly_report_and_trend_accuracy` in `backend/tests/test_api.py`.

**Test result:** PASS (Automated API tests)

---

## Frontend & Cross-Layer Bugs (API + UI Categories)

## BUG-003: Pagination totalPages uses Math.floor instead of Math.ceil

**Status:** VERIFIED

**Severity:** High

**Affected area:** Frontend

**Affected file:** `frontend/src/App.jsx`

**Line reference:** Line 137 (original)

**Problem description:**
`totalPages` was computed as `Math.max(1, Math.floor(total / perPage))`.

**Expected behavior:**
With 11 total records and `perPage = 10`, `totalPages` should be `2` (`Math.ceil(11 / 10)`), enabling the **Next** button.

**Actual behavior:**
`Math.floor(11 / 10)` evaluated to `1`, disabling the **Next** button (`page >= totalPages`) and making page 2 unreachable.

**Steps to reproduce:**
1. Add 11 expenses so `total = 11` and `perPage = 10`.
2. Inspect the pagination controls at the bottom of the Expenses table.
3. Observe `Page 1 / 1 (total 11)` with **Next** disabled.

**Root cause:**
Used `Math.floor` instead of `Math.ceil`.

**Solution implemented:**
Updated to `Math.max(1, Math.ceil(total / perPage))` and added a `useEffect` to clamp `page` to `totalPages` if deleting the last item on a page reduces `totalPages`.

**Files changed:**
- `frontend/src/App.jsx`

**Verification:**
Verified via `npm run build` (`vite build` PASS) and manual browser testing with 11 active expenses: Page 1 displayed 10 records, Page 2 displayed the remaining 1 record (`Dinner` with ₹200), and pagination controls behaved correctly.

**Test result:** PASS (Production build & manual browser pagination)

---

## BUG-004: Monthly trend chart crashes due to API response shape mismatch

**Status:** VERIFIED

**Severity:** Critical

**Affected area:** Integration (Frontend / Backend — `BUG-004/API` & `BUG-004/UI`)

**Affected file:** `frontend/src/App.jsx`, `backend/app.py`

**Line reference:** `frontend/src/App.jsx` lines 61–65 (original); `backend/app.py` lines 171–172 (original)

**Problem description:**
`GET /api/reports/monthly-trend` returns `{"trend_rows": [{"period": "YYYY-MM", "spend": ...}]}`, while `loadTrend()` in `App.jsx` read `data.monthly_series.map((row) => ({ month: row.month, total: row.total }))`.

**Expected behavior:**
The 6-month trend chart should parse `trend_rows` (`period` and `spend`) and render the bar chart without errors.

**Actual behavior:**
`data.monthly_series` was `undefined`, throwing `TypeError: Cannot read properties of undefined (reading 'map')` and displaying `chartError` instead of the trend chart.

**Steps to reproduce:**
1. Load the dashboard (`GET /api/reports/monthly-trend`).
2. Observe `trend_rows` in the API response vs `data.monthly_series` in `App.jsx`.

**Root cause:**
Mismatched JSON property names between backend (`trend_rows`, `period`, `spend`) and frontend (`monthly_series`, `month`, `total`).

**Solution implemented:**
Updated `loadTrend()` in `frontend/src/App.jsx` to check `r.ok`, read `data.trend_rows`, and map `row.period` → `month` and `Number(row.spend) || 0` → `total`.

**Files changed:**
- `frontend/src/App.jsx`

**Verification:**
- `BUG-004/API`: Backend `/api/reports/monthly-trend` shape verified by `test_monthly_report_and_trend_accuracy` (**PASS**) and live `GET /api/reports/monthly-trend` returning HTTP `200` (**PASS**).
- `BUG-004/UI`: Verified via `npm run build` (**PASS**) and manual browser testing at `http://localhost:5173` (monthly trend chart rendered ₹300 after adding ₹100 and ₹200 expenses).

**Test result:** PASS (`BUG-004/API` & `BUG-004/UI`)

---

## BUG-005: Category BarChart dataKey "value" does not match API key "amt"

**Status:** VERIFIED

**Severity:** High

**Affected area:** Integration (Frontend / Backend — `BUG-005/API` & `BUG-005/UI`)

**Affected file:** `frontend/src/App.jsx`, `backend/app.py`

**Line reference:** `frontend/src/App.jsx` line 256 (original); `backend/app.py` line 151 (original)

**Problem description:**
`GET /api/reports/monthly` returns `category_totals_for_chart` items with keys `{"name": ..., "amt": ...}`, while the Recharts `<Bar>` in `App.jsx` used `dataKey="value"`.

**Expected behavior:**
The category bar chart should render bars corresponding to each category's monthly total (`amt`).

**Actual behavior:**
Recharts rendered the axes and grid, but no bars appeared because `value` was `undefined` on every data point.

**Steps to reproduce:**
1. Add expenses in the current month.
2. Inspect the Reporting chart in the UI and compare with `category_totals_for_chart` from `GET /api/reports/monthly`.

**Root cause:**
`dataKey="value"` in `<Bar>` did not match the `"amt"` field returned by the API.

**Solution implemented:**
Updated `<Bar dataKey="amt" fill="#1d9bf0" name="Total" />` in `frontend/src/App.jsx` and added an empty-state message when `monthlyByCat.length === 0`.

**Files changed:**
- `frontend/src/App.jsx`

**Verification:**
- `BUG-005/API`: Backend `category_totals_for_chart` keys (`name`, `amt`) verified by `test_monthly_report_and_trend_accuracy` (**PASS**) and live `GET /api/reports/monthly` returning HTTP `200` (**PASS**).
- `BUG-005/UI`: Verified via `npm run build` (**PASS**) and manual browser testing at `http://localhost:5173` (category chart rendered ₹300 after adding ₹100 and ₹200 expenses).

**Test result:** PASS (`BUG-005/API` & `BUG-005/UI`)

---

## BUG-006: Expense page total concatenates amounts as strings

**Status:** FIXED

**Severity:** Medium

**Affected area:** Frontend

**Affected file:** `frontend/src/App.jsx`

**Line reference:** Line 136 (original)

**Problem description:**
The API returns `amount` as a string (e.g., `"12.50"`). `App.jsx` computed `expenses.reduce((a, e) => a + e.amount, 0)`, which performed JavaScript string concatenation (`0 + "12.50" + "8.25" === "012.508.25"`).

**Expected behavior:**
`pageTotal` should numerically sum the amounts on the current page and format to 2 decimal places (e.g., `20.75`).

**Actual behavior:**
Displayed concatenated strings such as `012.508.25`.

**Steps to reproduce:**
1. Add two expenses (`12.50` and `8.25`).
2. Observe the `Sum on this page` text in the Reporting card.

**Root cause:**
`e.amount` is a string in JSON and was added directly to `0` without `Number(...)` conversion.

**Solution implemented:**
Updated `pageTotal` to `expenses.reduce((a, e) => a + (Number(e.amount) || 0), 0)` and formatted output with `pageTotal.toFixed(2)`.

**Files changed:**
- `frontend/src/App.jsx`

**Verification:**
Verified by static inspection and `npm run build` (**PASS**); live browser calculation check with multiple expenses is **NOT RUN**.

**Test result:** NOT RUN (browser check) / PASS (production build)

---

## BUG-009: Missing frontend validation, HTTP error handling, UTC date shift, and mobile table overflow

**Status:** FIXED

**Severity:** Medium

**Affected area:** Frontend

**Affected file:** `frontend/src/App.jsx`, `frontend/src/index.css`

**Line reference:** `frontend/src/App.jsx` lines 34–134, 143–335 (original); `frontend/src/index.css`

**Problem description:**
- `loadCategories`, `loadExpenses`, `loadMonthlyReport`, and `removeExpense` did not check `r.ok` or handle network errors.
- Submitting the expense form without selecting a category or with a negative/invalid amount sent invalid payloads to the backend.
- Default date used `new Date().toISOString().slice(0, 10)` (UTC), which can differ from the user's local calendar date.
- `<table>` lacked a horizontal scroll container on mobile screens, labels lacked `htmlFor`/`id` bindings, and empty states were missing.

**Expected behavior:**
Client-side validation catches empty categories and non-positive amounts, API errors are surfaced clearly, default dates use local time, and the layout/table remain usable on mobile.

**Actual behavior:**
Silent failures on fetch errors, confusing `"invalid category"` error on empty select, UTC date off-by-one near midnight, and potential horizontal overflow on mobile.

**Root cause:**
Missing `r.ok` checks, missing client-side validation, UTC `toISOString()` usage, and missing responsive table wrapper.

**Solution implemented:**
Added `try/catch` and `!r.ok` checks across all `fetch` calls, added client-side validation in `addCategory` and `addExpense`, added `getLocalDateString()`, added category delete buttons (`×`), added empty states, associated `<label htmlFor>` with input IDs, wrapped `<table>` in `.table-wrap`, and added mobile `@media (max-width: 640px)` styles.

**Files changed:**
- `frontend/src/App.jsx`
- `frontend/src/index.css`

**Verification:**
Verified via `npm run build` (**PASS**) and initial load at `http://localhost:5173`; interactive form validation and mobile responsive checks in browser are **NOT RUN**.

**Test result:** NOT RUN (interactive/responsive browser checks) / PASS (production build)

---

## Non-Blocking Cleanup / Maintenance Items

### 1. `datetime.utcnow()` DeprecationWarning (Python 3.13 / SQLAlchemy)
- **Observed in:** `backend/models.py` (lines 11, 22) and `backend/app.py` (`report_monthly`, `report_monthly_trend`).
- **Details:** Python 3.13 emits `DeprecationWarning: datetime.datetime.utcnow() is deprecated and scheduled for removal in a future version`.
- **Impact:** Non-blocking; all endpoints and tests function normally.
- **Recommended cleanup:** Replace `datetime.utcnow` with timezone-aware UTC (`datetime.now(timezone.utc)`) in a future maintenance pass.

---

## Manual Browser Verification Checklist

### Verified in Browser (`PASS`)
- [x] **Add Category:** Created `Food` category.
- [x] **Add Expenses:** Added ₹100 and ₹200 expenses, plus 10 additional ₹10 expenses.
- [x] **Charts:** Category chart and monthly trend chart both displayed ₹300 after adding ₹100 and ₹200 expenses.
- [x] **Delete Expense:** Deleted the ₹100 expense; remaining expense was ₹200.
- [x] **Pagination:** With 11 active expenses, Page 1 displayed 10 records, Page 2 displayed the remaining 1 record (`Dinner` with ₹200), and pagination controls behaved correctly.

### Pending Browser Checks (`NOT RUN`)
- [ ] **Duplicate Category Validation:** Attempt adding a duplicate category name (exact and case-insensitive) in the browser UI and verify the error message.
- [ ] **Invalid Expense Input Validation:** Attempt invalid submissions in the browser UI (empty category, negative/zero/non-numeric amount) and verify client-side validation messages.
- [ ] **Page Total Numeric Display:** Explicitly verify `Sum on this page` displays the formatted 2-decimal numeric sum rather than string concatenation.
- [ ] **Delete Category:** Attempt to delete a category with active expenses (verify `409` error message) and delete an empty category (verify it succeeds).
- [ ] **Console & Mobile Responsive Layout:** Confirm zero unexpected errors in browser DevTools Console and verify mobile (`<= 640px`) responsive layout.
