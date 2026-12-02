## Bugs I Found and Fixed

While working on this assignment, I went through the backend and frontend code and found some issues that were affecting the application. I fixed the following problems.

### Backend Changes (`app.py`)

**1. Pagination was showing incorrect records**

The offset calculation was incorrect. I changed it to `(page - 1) * per_page` so that the correct expenses are shown on each page.

**2. Deleted expenses were still appearing**

I added `filter_by(is_deleted=0)` to the expense query so deleted expenses are not shown in the list.

**3. Expense count was incorrect**

I changed the count calculation to `q.count()` so it counts only active expenses.

### Frontend Changes (`App.js`)

**4. Monthly trend was not loading correctly**

The frontend was using `monthly_series`, but the backend was returning `trend_rows`. I updated the code to use the correct response.

**5. Monthly trend data was not mapped correctly**

I changed the mapping to use `period` and `spend` from the backend response.

**6. Category chart was not displaying properly**

I changed the chart data key from `value` to `amt` to match the backend data.

**7. Total amount calculation was incorrect**

I used `Number(e.amount)` because the amount was being treated as a string instead of a number.

**8. Pagination was not calculating the last page correctly**

I replaced `Math.floor()` with `Math.ceil()` so the last page is also counted.

**9. Category dropdown was not clear**

I changed the placeholder to `Select Category` so it is easier to understand.

### Technologies Used

- Python and Flask
- React and Vite
- MySQL
- JavaScript

### Testing

I checked the following parts of the application:

- Expense listing and pagination
- Deleted expense filtering
- Expense count
- Category and expense forms
- Monthly report chart
- Monthly trend chart
- Total amount calculation

### Final Note

I made these changes to fix the issues I found while going through the project. I kept the existing application structure and focused on making the current features work correctly.
