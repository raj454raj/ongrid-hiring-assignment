import unittest
from datetime import date, datetime

from config import Config

# Use an isolated SQLite database so the API tests do not need a MySQL server.
Config.SQLALCHEMY_DATABASE_URI = "sqlite://"

from app import create_app
from models import Category, Expense, db


class ExpenseApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.context = self.app.app_context()
        self.context.push()
        db.drop_all()
        db.create_all()
        self.client = self.app.test_client()
        self.category = Category(name="Food")
        db.session.add(self.category)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def expense_payload(self, **overrides):
        payload = {
            "category_id": self.category.id,
            "amount": "12.50",
            "expense_date": "2026-01-15",
        }
        payload.update(overrides)
        return payload

    def test_invalid_expense_fields_return_json_400_without_inserting(self):
        cases = [
            ({}, "category_id, amount, expense_date required"),
            ({"category_id": "bad", "amount": 1, "expense_date": "2026-01-15"}, "invalid category id"),
            (self.expense_payload(amount=""), "amount must be a number greater than 0"),
            (self.expense_payload(amount="not-a-number"), "amount must be a number greater than 0"),
            (self.expense_payload(amount=0), "amount must be a number greater than 0"),
            (self.expense_payload(amount=-1), "amount must be a number greater than 0"),
            (self.expense_payload(amount="NaN"), "amount must be a number greater than 0"),
            (self.expense_payload(amount="1" * 33), "amount must be 32 characters or fewer"),
            (self.expense_payload(expense_date="2026-02-30"), "expense_date must be a valid YYYY-MM-DD date"),
            (self.expense_payload(expense_date=123), "expense_date must be a valid YYYY-MM-DD date"),
            (self.expense_payload(description={"bad": "type"}), "description must be a string"),
        ]
        for payload, expected_error in cases:
            with self.subTest(payload=payload):
                response = self.client.post("/api/expenses", json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json["error"], expected_error)
                self.assertEqual(Expense.query.count(), 0)

        malformed = self.client.post(
            "/api/expenses", data="{", content_type="application/json"
        )
        self.assertEqual(malformed.status_code, 400)
        self.assertEqual(Expense.query.count(), 0)

    def test_expense_creation_accepts_valid_amount_and_date(self):
        response = self.client.post(
            "/api/expenses", json=self.expense_payload(amount="12.50")
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Expense.query.count(), 1)

    def test_list_excludes_soft_deleted_rows_and_paginates_filtered_results(self):
        for index in range(12):
            db.session.add(
                Expense(
                    category_id=self.category.id,
                    amount=str(index + 1),
                    expense_date=date(2026, 1, 1),
                    is_deleted=0,
                )
            )
        db.session.commit()
        deleted_id = Expense.query.filter_by(amount="12").one().id
        self.assertEqual(
            self.client.delete(f"/api/expenses/{deleted_id}").status_code, 200
        )

        first = self.client.get("/api/expenses?page=1&per_page=10").json
        second = self.client.get("/api/expenses?page=2&per_page=10").json

        self.assertEqual(first["total"], 11)
        self.assertEqual(len(first["items"]), 10)
        self.assertEqual(len(second["items"]), 1)
        self.assertNotIn(
            deleted_id, [item["id"] for item in first["items"] + second["items"]]
        )

    def test_invalid_pagination_returns_json_400(self):
        for query in ("page=zero", "page=0", "per_page=-1"):
            with self.subTest(query=query):
                response = self.client.get(f"/api/expenses?{query}")
                self.assertEqual(response.status_code, 400)
                self.assertIsInstance(response.json["error"], str)

    def test_malformed_resource_ids_return_json_400(self):
        for path in ("/api/categories/not-an-id", "/api/expenses/not-an-id"):
            with self.subTest(path=path):
                response = self.client.delete(path)
                self.assertEqual(response.status_code, 400)
                self.assertIsInstance(response.json["error"], str)

    def test_category_validation_and_safe_deletion(self):
        for payload in ({}, {"name": 123}, {"name": " "}, {"name": "x" * 129}, []):
            with self.subTest(payload=payload):
                response = self.client.post("/api/categories", json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertIsInstance(response.json["error"], str)

        db.session.add(
            Expense(
                category_id=self.category.id,
                amount="3",
                expense_date=date(2026, 1, 1),
                is_deleted=1,
            )
        )
        db.session.commit()
        blocked = self.client.delete(f"/api/categories/{self.category.id}")
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(Category.query.count(), 1)
        self.assertEqual(Expense.query.count(), 1)

        unused = Category(name="Unused")
        db.session.add(unused)
        db.session.commit()
        deleted = self.client.delete(f"/api/categories/{unused.id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(Category.query.filter_by(name="Unused").count(), 0)

    def test_monthly_trend_ignores_invalid_legacy_amounts_and_keeps_response_shape(self):
        today = datetime.utcnow().date()
        for amount in ("12.5", "", "not-a-number", "NaN", "Infinity"):
            db.session.add(
                Expense(
                    category_id=self.category.id,
                    amount=amount,
                    expense_date=today,
                )
            )
        db.session.commit()

        response = self.client.get("/api/reports/monthly-trend")
        rows = response.json["trend_rows"]
        current = next(row for row in rows if row["period"] == today.strftime("%Y-%m"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(rows), 6)
        self.assertEqual(set(current), {"period", "spend"})
        self.assertEqual(current["spend"], 12.5)

    def test_monthly_report_ignores_invalid_legacy_amounts_and_keeps_response_shape(self):
        today = datetime.utcnow().date()
        for amount in ("25.75", "", "not-a-number", "NaN", "Infinity"):
            db.session.add(
                Expense(
                    category_id=self.category.id,
                    amount=amount,
                    expense_date=today,
                )
            )
        db.session.commit()

        response = self.client.get(
            f"/api/reports/monthly?year={today.year}&month={today.month}"
        )
        data = response.json

        self.assertEqual(response.status_code, 200)
        self.assertEqual(data["year"], today.year)
        self.assertEqual(data["month"], today.month)
        self.assertEqual(
            data["by_category"], [{"category_name": "Food", "total": 25.75}]
        )
        self.assertEqual(
            data["category_totals_for_chart"], [{"name": "Food", "amt": 25.75}]
        )


if __name__ == "__main__":
    unittest.main()
