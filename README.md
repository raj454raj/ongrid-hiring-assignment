# Expense Tracker — OnGrid Full Stack Assignment

Personal expense tracker built with **React (Vite)**, **Flask (SQLAlchemy)**, and **MySQL**.

## Project Structure

- `backend/` — Flask REST API, SQLAlchemy models, MySQL schema, and API tests (`backend/tests/`)
- `frontend/` — React + Vite + Recharts dashboard
- `BUGS.md` — Detailed bug audit, root causes, fixes, and verification results

## Prerequisites

- Python 3.10+
- Node.js 18+ and npm
- MySQL Server 8.0+

## Database Setup

1. Ensure your local MySQL server is running (port `3306`).
2. Create the database and tables using `backend/schema.sql`:

```powershell
mysql -u root -p < backend/schema.sql
```

## Environment Configuration

1. Copy `backend/.env.example` to `backend/.env` (if not already present):
   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```
2. Edit `backend/.env` and set your local `MYSQL_PASSWORD` and a `SECRET_KEY`.
   > **Note:** Never commit `backend/.env` to version control.

## Running the Backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

The Flask API runs on `http://127.0.0.1:5001`.

## Running the Frontend

```powershell
cd frontend
npm ci
npm run dev
```

The Vite dev server runs on `http://localhost:5173` and proxies `/api` requests to `http://127.0.0.1:5001`.

To create a production build:

```powershell
cd frontend
npm run build
```

## Running Backend Tests

Backend unit and API integration tests run against an isolated in-memory SQLite database (with foreign-key constraints enabled) and do not modify your MySQL data:

```powershell
cd backend
.\venv\Scripts\python.exe -m unittest discover -s tests -v
```
