"""
API regression tests. They run against a real MySQL database named by
TEST_MYSQL_DATABASE (default: expense_tracker_test), which is created if missing
and wiped between tests. Connection settings come from backend/.env.
"""
import os
import sys
from datetime import date

import pymysql
import pytest
from dotenv import load_dotenv

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)
load_dotenv(os.path.join(BACKEND_DIR, ".env"))

TEST_DB = os.getenv("TEST_MYSQL_DATABASE", "expense_tracker_test")
conn = pymysql.connect(
    host=os.getenv("MYSQL_HOST", "127.0.0.1"),
    port=int(os.getenv("MYSQL_PORT", "3306")),
    user=os.getenv("MYSQL_USER", "root"),
    password=os.getenv("MYSQL_PASSWORD", ""),
)
with conn.cursor() as cur:
    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{TEST_DB}`")
conn.close()
os.environ["MYSQL_DATABASE"] = TEST_DB

from app import create_app  # noqa: E402
from models import db  # noqa: E402

app = create_app()


@pytest.fixture()
def client():
    with app.app_context():
        db.session.execute(db.text("DELETE FROM expense"))
        db.session.execute(db.text("DELETE FROM category"))
        db.session.commit()
    return app.test_client()


def make_category(client, name="Food"):
    r = client.post("/api/categories", json={"name": name})
    assert r.status_code == 201
    return r.get_json()["id"]


def make_expense(client, cid, amount="10.50", day="2026-12-01", description=""):
    r = client.post(
        "/api/expenses",
        json={"category_id": cid, "amount": amount, "expense_date": day, "description": description},
    )
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


def test_first_page_returns_newest_rows(client):
    cid = make_category(client)
    for i in range(12):
        make_expense(client, cid, day=f"2026-12-{i + 1:02d}", description=f"e{i}")
    page1 = client.get("/api/expenses?page=1&per_page=10").get_json()
    page2 = client.get("/api/expenses?page=2&per_page=10").get_json()
    assert [x["description"] for x in page1["items"]][:2] == ["e11", "e10"]
    assert len(page1["items"]) == 10
    assert len(page2["items"]) == 2
    assert page1["total"] == 12


def test_deleted_expenses_are_hidden_and_not_counted(client):
    cid = make_category(client)
    keep = make_expense(client, cid)
    gone = make_expense(client, cid)
    assert client.delete(f"/api/expenses/{gone}").status_code == 200
    data = client.get("/api/expenses").get_json()
    assert [x["id"] for x in data["items"]] == [keep]
    assert data["total"] == 1
    assert client.delete(f"/api/expenses/{gone}").status_code == 404


@pytest.mark.parametrize("amount", ["abc", "-5", "0", "1.234", "", None, "NaN", "Infinity"])
def test_invalid_amount_rejected(client, amount):
    cid = make_category(client)
    r = client.post("/api/expenses", json={"category_id": cid, "amount": amount, "expense_date": "2026-12-01"})
    assert r.status_code == 400


def test_invalid_payloads_return_400_not_500(client):
    cid = make_category(client)
    base = {"category_id": cid, "amount": "5", "expense_date": "2026-12-01"}
    assert client.post("/api/expenses", json={**base, "expense_date": "not-a-date"}).status_code == 400
    assert client.post("/api/expenses", json={**base, "category_id": "x"}).status_code == 400
    assert client.post("/api/expenses", json={**base, "category_id": 999999}).status_code == 400
    assert client.post("/api/expenses", data="not json").status_code == 400
    assert client.get("/api/expenses?page=abc").status_code == 200
    assert client.get("/api/expenses?page=0").status_code == 400
    assert client.get("/api/reports/monthly?year=2026&month=13").status_code == 400
    assert client.get("/api/reports/monthly-trend?year=2026&month=0").status_code == 400


def test_monthly_report_sums_decimals_exactly(client):
    food = make_category(client, "Food")
    travel = make_category(client, "Travel")
    make_expense(client, food, "0.10")
    make_expense(client, food, "0.20")
    make_expense(client, travel, "100")
    deleted = make_expense(client, travel, "999")
    client.delete(f"/api/expenses/{deleted}")
    make_expense(client, travel, "50", day="2026-11-30")
    data = client.get("/api/reports/monthly?year=2026&month=12").get_json()
    assert data["category_totals_for_chart"] == [
        {"name": "Food", "amt": 0.3},
        {"name": "Travel", "amt": 100.0},
    ]
    assert data["total"] == 100.3


def test_trend_covers_six_months_ending_at_requested_month(client):
    cid = make_category(client)
    make_expense(client, cid, "20", day="2026-12-31")
    make_expense(client, cid, "5.25", day="2026-07-01")
    make_expense(client, cid, "99", day="2026-06-30")
    rows = client.get("/api/reports/monthly-trend?year=2026&month=12").get_json()["trend_rows"]
    assert [r["period"] for r in rows] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]
    assert rows[0]["spend"] == 5.25
    assert rows[-1]["spend"] == 20.0


def test_trend_defaults_to_current_month(client):
    rows = client.get("/api/reports/monthly-trend").get_json()["trend_rows"]
    assert rows[-1]["period"] == date.today().strftime("%Y-%m")


def test_delete_category(client):
    used = make_category(client, "Used")
    eid = make_expense(client, used)
    r = client.delete(f"/api/categories/{used}")
    assert r.status_code == 409
    client.delete(f"/api/expenses/{eid}")
    assert client.delete(f"/api/categories/{used}").status_code == 200
    unused = make_category(client, "Unused")
    assert client.delete(f"/api/categories/{unused}").status_code == 200
    assert client.get("/api/categories").get_json() == []


def test_category_validation(client):
    make_category(client, "Food")
    assert client.post("/api/categories", json={"name": "Food"}).status_code == 409
    assert client.post("/api/categories", json={"name": "   "}).status_code == 400
    assert client.post("/api/categories", json={"name": "x" * 129}).status_code == 400


def test_unknown_route_returns_json(client):
    r = client.get("/api/nope")
    assert r.status_code == 404
    assert "error" in r.get_json()
