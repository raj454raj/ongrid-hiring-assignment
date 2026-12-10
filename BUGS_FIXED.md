# Bugs fixed

## How the bugs were found

1. **Read through the code first.** I read every backend and frontend file and compared the JSON each endpoint returns with the fields `App.jsx` reads from it.
2. **Ran the app as shipped.** I used MySQL 8 in Docker with the original `schema.sql`. The backend crashed on startup (bug 1).
3. **Called the API with a script.** I created 12 expenses, then paged, deleted and reported on them, and sent bad input. I wrote down every wrong result and every HTTP 500, and checked the Flask traceback for each 500.
4. **Opened the UI in headless Edge (Playwright).** I took screenshots and captured console errors at 1280px and 375px wide, once with valid data and once after an invalid amount had been saved.
5. **Wrote regression tests.** `backend/tests/test_api.py` has 17 tests. Against the original `app.py`, **14 fail**. After the fix, all 17 pass. A Playwright run then covered all UI flows end to end.

## Bugs

| # | Area | Symptom (observed) | Root cause | Fix |
|---|------|--------------------|-----------|-----|
| 1 | Setup | Backend dies at startup: `RuntimeError: 'cryptography' package is required for sha256_password or caching_sha2_password auth methods` | MySQL 8 uses `caching_sha2_password` by default. PyMySQL can only use it when `cryptography` is installed, and `cryptography` was missing from `requirements.txt`. | Added `cryptography` to `requirements.txt` |
| 2 | Backend pagination | Page 1 returned rows 11–20, so with 2 expenses the table was empty even though the pager said "total 2" | `offset = page * per_page` treats a 1-based page number as 0-based | `offset = (page - 1) * per_page`. Also rejects `page < 1` and `per_page` outside 1–50 with a 400 |
| 3 | Backend list | Deleted expenses stayed in the table and in `total` | `list_expenses` and the count query did not filter on `is_deleted` | Both now use `Expense.is_deleted == 0`. Deleting an already-deleted expense returns 404 |
| 4 | Data type / validation | Any string was saved as an amount. One `"abc"` made `/reports/monthly` and `/reports/monthly-trend` return 500 for that month from then on (`float('abc')`). Negative amounts, zero and `1.234` were also accepted | `amount` was `VARCHAR(32)` and the API never validated it. Totals were summed with `float` | Column changed to `DECIMAL(12,2)` in both the model and `schema.sql`. The API rejects anything that is not a positive number with at most 2 decimals. Report totals are computed in SQL (`SUM` with `GROUP BY`) and stay exact Decimals until they are serialized, so `0.10 + 0.20` gives `0.3` |
| 5 | Frontend ↔ backend contract | Trend card showed `Cannot read properties of undefined (reading 'map')` | The frontend read `data.monthly_series[].month/total`, but the API returns `trend_rows[].period/spend` | The frontend now reads `trend_rows` with `period`/`spend` and checks `response.ok` |
| 6 | Frontend ↔ backend contract | Category chart drew axes and labels but no bars | `<Bar dataKey="value">`, but the API sends `{name, amt}` | `dataKey="amt"` |
| 7 | Frontend | "Sum on this page" showed `010.5010.5010.5010.50` | `amount` arrives as a string, so `a + e.amount` joined strings together | Converts with `Number(e.amount)` and formats to 2 decimals. Moved under the table it describes. The report card now shows the month total from the API |
| 8 | Frontend pagination | With 14 expenses the pager said "Page 1 / 1", so page 2 could not be reached | `Math.floor(total / perPage)` | `Math.ceil`. If deleting the last rows empties the current page, the view moves back to the last page that still has rows |
| 9 | Backend delete category | `DELETE /api/categories/<id>` returned 500 with `IntegrityError (1048, "Column 'category_id' cannot be null")` | The relationship has no cascade, so when a category is deleted the ORM sets `category_id = NULL` on its expenses, and that column is `NOT NULL` | Returns 409 while the category has active expenses. Otherwise it removes the remaining soft-deleted rows and then the category. The UI has a × on each category chip and shows the 409 message |
| 10 | Backend input handling | 500 errors (Werkzeug HTML page) for a non-numeric `category_id`, an invalid date, `month=13`, or a non-JSON body | Unchecked `int()`, `strptime()` and `date()` calls | All inputs are validated and bad input gets a JSON 400. Global error handlers make every error, including 404 and 500, a JSON `{"error": ...}` response, so the frontend never tries to parse HTML |
| 11 | Dates / time zone | If no date was picked, the expense was saved with today's **UTC** date (in IST before 05:30 that is yesterday). The trend window used `utcnow()` | `new Date().toISOString()` and `datetime.utcnow()` | The date input is pre-filled with the local date. The frontend sends its local year/month to `/monthly-trend`, which also accepts `year`/`month`. The server-side default is `date.today()` |
| 12 | Frontend report filter | Clearing the year or typing month `13` sent `year=0` or `month=13`, which returned 500 | Unvalidated `Number()` inputs | Month is now a dropdown of month names. The year is checked (1900–9999) before any request. A response that arrives after a newer one is discarded, so it cannot overwrite the chart |

## UI and code-quality improvements

- **Layout:** two-column dashboard grid (categories and add-expense, then the two charts side by side, then the table full width). It becomes one column below 860px. Below 520px, expense rows stack so the page never scrolls sideways (checked at 375px and 768px).
- **States:** empty states for the chart and table, inline validation messages, a disabled submit button while saving, right-aligned 2-decimal amounts, and readable tooltips on the dark theme.
- **Accessibility and hygiene:** labels are linked to inputs, the category delete button has an `aria-label`, and an inline favicon removes the console 404.
- **Code:** one `api()` fetch helper with error handling, shared serialization and validation helpers in the backend, `db.session.get` instead of the deprecated `Query.get`, and `server_default=now()` instead of the deprecated `datetime.utcnow`.
- **Tests:** `pytest` suite in `backend/tests/` and setup docs in the README.

## Verification

- `python -m pytest -q tests`: 17 passed. The original `app.py` fails 14 of them.
- `npm run build`: succeeds.
- Browser end-to-end run with Playwright and Edge against the running Flask, MySQL and Vite stack: all checks pass with no console errors. It covers adding categories (including empty and duplicate names), expense form validation, adding expenses through the UI, the table, page sum, month total, both charts, 12-row pagination, deleting rows from the last page, category delete (blocked and allowed), switching the report period with the empty state and year validation, and no sideways scrolling at 375px and 768px.

## Note on the reference dashboard

The Google Drive link in the README needs a sign-in (HTTP 401), so I could not compare against it directly. The layout keeps every widget the original code defines (categories, add expense, monthly report by category, 6-month trend, paginated table) and makes each one work and fill with data. See `docs/dashboard.png` and `docs/dashboard-mobile.png`.
