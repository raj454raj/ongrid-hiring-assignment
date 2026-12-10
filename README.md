## Assignment submission guidelines

1. Find **atleast 5 issues** in the code base (Frontend and/or Backend)
2. Record a video sharing your screen and turning on your video to explain how did you go about solving the assignment.
3. Submit this form - https://forms.gle/AK9U6VjnuDFRS7R36


### Evaluation Criteria
- How have you reached at the bugs?
- Quality of your solutions
- After resolving all the bugs, the dashboard should look something like this - https://drive.google.com/file/d/1s07a-L_rAT8OgFg28D3gp-stxJJUHdd2/view?usp=sharing


## Expense tracker (assignment)

Flask API + React (Vite). MySQL for data.

Setup details are intentionally minimal — get the backend and frontend running, fix what breaks, and wire the app end-to-end.

- **backend/** — Flask application  
- **frontend/** — React application  

Setup the database and environment variables to connect.

See [BUGS_FIXED.md](BUGS_FIXED.md) for the issues found and fixed.

## Setup

Requirements: Python 3.10+, Node 18+, MySQL 8 (local install or Docker).

### 1. MySQL

Using Docker:

```bash
docker run -d --name expense-mysql -p 3306:3306 \
  -e MYSQL_ROOT_PASSWORD=root -e MYSQL_USER=expense -e MYSQL_PASSWORD=expense \
  mysql:8.0
# wait until `docker exec expense-mysql mysqladmin ping -uroot -proot` reports "alive", then:
docker exec -i expense-mysql mysql -uroot -proot < backend/schema.sql
docker exec expense-mysql mysql -uroot -proot -e \
  "GRANT ALL ON expense_tracker.* TO 'expense'@'%'; GRANT ALL ON expense_tracker_test.* TO 'expense'@'%';"
```

With a local MySQL server, run `mysql -u root -p < backend/schema.sql` and use your own credentials in `.env`.

If you created the database from the **old** schema (`amount VARCHAR(32)`), migrate it (rows with non-numeric amounts must be fixed or removed first):

```sql
ALTER TABLE expense MODIFY amount DECIMAL(12, 2) NOT NULL;
ALTER TABLE expense MODIFY is_deleted TINYINT(1) NOT NULL DEFAULT 0;
```

### 2. Backend (Flask, port 5001)

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # Windows: copy .env.example .env — then set MYSQL_* values
python app.py
```

`cryptography` is required: MySQL 8 uses `caching_sha2_password` auth, which PyMySQL cannot perform without it.

### 3. Frontend (Vite, port 5173)

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to `http://127.0.0.1:5001`.

### Tests

The API tests run against a separate MySQL database (`expense_tracker_test` by default, override with `TEST_MYSQL_DATABASE`), which is created if the configured user has permission and is wiped between tests.

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q tests
```

### API

| Method | Path | Notes |
| --- | --- | --- |
| GET / POST | `/api/categories` | POST `{name}`; 409 if it exists |
| DELETE | `/api/categories/<id>` | 409 while the category has active expenses |
| GET | `/api/expenses?page=1&per_page=10` | 1-based pages, `per_page` ≤ 50, excludes deleted |
| POST | `/api/expenses` | `{category_id, amount, expense_date: YYYY-MM-DD, description?}`; amount > 0, ≤ 2 decimals |
| DELETE | `/api/expenses/<id>` | soft delete |
| GET | `/api/reports/monthly?year=&month=` | per-category totals and month `total` |
| GET | `/api/reports/monthly-trend?year=&month=` | 6 months ending at the given month (default: current) |

Errors are returned as JSON `{"error": "..."}`.