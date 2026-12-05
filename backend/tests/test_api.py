import os
import sys
import unittest

os.environ["SKIP_DEFAULT_APP_CREATE"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import event
from app import create_app
from models import db


class ExpenseTrackerApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            }
        )
        with self.app.app_context():
            @event.listens_for(db.engine, "connect")
            def _enable_sqlite_fk(dbapi_connection, _record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

            db.drop_all()
            db.create_all()

        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def _create_category(self, name="Food"):
        res = self.client.post("/api/categories", json={"name": name})
        self.assertEqual(res.status_code, 201)
        return res.get_json()["id"]

    def _create_expense(self, category_id, amount="12.50", expense_date="2026-12-05", description="Lunch"):
        return self.client.post(
            "/api/expenses",
            json={
                "category_id": category_id,
                "amount": amount,
                "expense_date": expense_date,
                "description": description,
            },
        )

    def test_category_crud_and_duplicates(self):
        res = self.client.get("/api/categories")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), [])

        # Empty and oversized names rejected
        self.assertEqual(self.client.post("/api/categories", json={"name": "   "}).status_code, 400)
        self.assertEqual(self.client.post("/api/categories", json={"name": "x" * 129}).status_code, 400)

        cid = self._create_category("Food")
        # Exact and case-insensitive duplicates rejected
        self.assertEqual(self.client.post("/api/categories", json={"name": "Food"}).status_code, 409)
        self.assertEqual(self.client.post("/api/categories", json={"name": "food"}).status_code, 409)

        # Delete empty category succeeds
        del_res = self.client.delete(f"/api/categories/{cid}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(self.client.delete(f"/api/categories/{cid}").status_code, 404)

    def test_delete_category_with_active_and_soft_deleted_expenses(self):
        cid = self._create_category("Travel")
        exp_res = self._create_expense(cid, amount="50.00")
        self.assertEqual(exp_res.status_code, 201)
        eid = exp_res.get_json()["id"]

        # Active expense prevents category deletion (no 500 FK crash)
        blocked = self.client.delete(f"/api/categories/{cid}")
        self.assertEqual(blocked.status_code, 409)

        # Soft-delete the expense, then category deletion succeeds cleanly
        self.assertEqual(self.client.delete(f"/api/expenses/{eid}").status_code, 200)
        allowed = self.client.delete(f"/api/categories/{cid}")
        self.assertEqual(allowed.status_code, 200)

    def test_expense_pagination_and_soft_delete_filtering(self):
        cid = self._create_category("Groceries")
        created_ids = []
        for i in range(11):
            r = self._create_expense(cid, amount="10.00", description=f"Item {i + 1}")
            self.assertEqual(r.status_code, 201)
            created_ids.append(r.get_json()["id"])

        # Page 1 returns 10 items, Page 2 returns 1 item
        p1 = self.client.get("/api/expenses?page=1&per_page=10").get_json()
        self.assertEqual(len(p1["items"]), 10)
        self.assertEqual(p1["total"], 11)

        p2 = self.client.get("/api/expenses?page=2&per_page=10").get_json()
        self.assertEqual(len(p2["items"]), 1)
        self.assertEqual(p2["total"], 11)

        # Soft-delete one item -> total becomes 10, item excluded
        self.assertEqual(self.client.delete(f"/api/expenses/{created_ids[0]}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/expenses/{created_ids[0]}").status_code, 404)

        p1_after = self.client.get("/api/expenses?page=1&per_page=10").get_json()
        self.assertEqual(len(p1_after["items"]), 10)
        self.assertEqual(p1_after["total"], 10)
        self.assertNotIn(created_ids[0], [item["id"] for item in p1_after["items"]])

        # Invalid pagination parameters return 400
        self.assertEqual(self.client.get("/api/expenses?page=0").status_code, 400)
        self.assertEqual(self.client.get("/api/expenses?page=-1").status_code, 400)
        self.assertEqual(self.client.get("/api/expenses?page=abc").status_code, 400)
        self.assertEqual(self.client.get("/api/expenses?per_page=0").status_code, 400)

    def test_expense_input_validation(self):
        cid = self._create_category("Utilities")
        invalid_payloads = [
            {"category_id": cid, "amount": "-5", "expense_date": "2026-12-05"},
            {"category_id": cid, "amount": "0", "expense_date": "2026-12-05"},
            {"category_id": cid, "amount": "abc", "expense_date": "2026-12-05"},
            {"category_id": cid, "amount": "NaN", "expense_date": "2026-12-05"},
            {"category_id": cid, "amount": "10.00", "expense_date": "2026-13-45"},
            {"category_id": cid, "amount": "10.00", "expense_date": "not-a-date"},
            {"category_id": 9999, "amount": "10.00", "expense_date": "2026-12-05"},
            {"category_id": "abc", "amount": "10.00", "expense_date": "2026-12-05"},
        ]
        for payload in invalid_payloads:
            res = self.client.post("/api/expenses", json=payload)
            self.assertEqual(res.status_code, 400, f"Expected 400 for {payload}, got {res.status_code}")

    def test_monthly_report_and_trend_accuracy(self):
        cid = self._create_category("Dining")
        self._create_expense(cid, amount="12.10", expense_date="2026-12-01")
        self._create_expense(cid, amount="12.20", expense_date="2026-12-02")
        deleted_res = self._create_expense(cid, amount="99.99", expense_date="2026-12-03")
        self.client.delete(f"/api/expenses/{deleted_res.get_json()['id']}")

        monthly = self.client.get("/api/reports/monthly?year=2026&month=12")
        self.assertEqual(monthly.status_code, 200)
        data = monthly.get_json()
        self.assertEqual(data["category_totals_for_chart"], [{"name": "Dining", "amt": 24.3}])

        # Invalid report parameters return 400
        self.assertEqual(self.client.get("/api/reports/monthly?year=2026&month=13").status_code, 400)
        self.assertEqual(self.client.get("/api/reports/monthly?year=2026&month=0").status_code, 400)
        self.assertEqual(self.client.get("/api/reports/monthly?year=abc&month=12").status_code, 400)

        trend = self.client.get("/api/reports/monthly-trend")
        self.assertEqual(trend.status_code, 200)
        trend_data = trend.get_json()
        self.assertIn("trend_rows", trend_data)
        self.assertEqual(len(trend_data["trend_rows"]), 6)
        self.assertIn("period", trend_data["trend_rows"][0])
        self.assertIn("spend", trend_data["trend_rows"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)

