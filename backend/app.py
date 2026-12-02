"""
Expense Tracker API — Flask + MySQL.
"""
from datetime import datetime, date
from calendar import monthrange
from decimal import Decimal, InvalidOperation
import math

from flask import Flask, jsonify, request
from flask_cors import CORS

from config import Config
from models import db, Category, Expense


def _positive_int(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.strip().isdecimal():
        parsed = int(value.strip())
    else:
        return None
    return parsed if 0 < parsed <= 2147483647 else None


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    CORS(app)

    with app.app_context():
        db.create_all()

    @app.route("/api/categories", methods=["GET"])
    def list_categories():
        rows = Category.query.order_by(Category.name).all()
        return jsonify([{"id": c.id, "name": c.name} for c in rows])

    @app.route("/api/categories", methods=["POST"])
    def create_category():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "request body must be a JSON object"}), 400
        raw_name = data.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            return jsonify({"error": "name required"}), 400
        name = raw_name.strip()
        if len(name) > 128:
            return jsonify({"error": "name must be 128 characters or fewer"}), 400
        if Category.query.filter_by(name=name).first():
            return jsonify({"error": "exists"}), 409
        c = Category(name=name)
        db.session.add(c)
        db.session.commit()
        return jsonify({"id": c.id, "name": c.name}), 201

    @app.route("/api/categories/<cid>", methods=["DELETE"])
    def delete_category(cid):
        cid = _positive_int(cid)
        if cid is None:
            return jsonify({"error": "invalid category id"}), 400
        c = Category.query.get(cid)
        if not c:
            return jsonify({"error": "not found"}), 404
        if Expense.query.filter_by(category_id=cid).first():
            return jsonify({"error": "category is in use"}), 400
        db.session.delete(c)
        db.session.commit()
        return jsonify({"ok": True})

    @app.route("/api/expenses", methods=["GET"])
    def list_expenses():
        try:
            page = int(request.args.get("page", 1))
            per_page = int(request.args.get("per_page", 10))
        except ValueError:
            return jsonify({"error": "page and per_page must be integers"}), 400
        if page < 1 or per_page < 1:
            return jsonify({"error": "page and per_page must be positive"}), 400
        per_page = min(per_page, 50)
        offset = (page - 1) * per_page
        q = Expense.query.filter_by(is_deleted=0)
        rows = q.order_by(Expense.expense_date.desc(), Expense.id.desc()).offset(offset).limit(per_page).all()
        total = q.count()
        return jsonify(
            {
                "items": [
                    {
                        "id": e.id,
                        "category_id": e.category_id,
                        "category_name": e.category.name if e.category else "",
                        "amount": str(e.amount),
                        "description": e.description or "",
                        "expense_date": e.expense_date.isoformat() if e.expense_date else None,
                    }
                    for e in rows
                ],
                "page": page,
                "per_page": per_page,
                "total": total,
            }
        )

    @app.route("/api/expenses", methods=["POST"])
    def create_expense():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"error": "request body must be a JSON object"}), 400
        raw_category_id = data.get("category_id")
        amount = data.get("amount")
        description = data.get("description", "")
        expense_date = data.get("expense_date")
        if raw_category_id is None or amount is None or not expense_date:
            return jsonify({"error": "category_id, amount, expense_date required"}), 400
        category_id = _positive_int(raw_category_id)
        if category_id is None:
            return jsonify({"error": "invalid category id"}), 400
        if not isinstance(description, str):
            return jsonify({"error": "description must be a string"}), 400
        try:
            numeric_amount = Decimal(str(amount))
        except (InvalidOperation, ValueError):
            return jsonify({"error": "amount must be a number greater than 0"}), 400
        if not numeric_amount.is_finite() or numeric_amount <= 0:
            return jsonify({"error": "amount must be a number greater than 0"}), 400
        if len(str(amount)) > 32:
            return jsonify({"error": "amount must be 32 characters or fewer"}), 400
        if not isinstance(expense_date, str):
            return jsonify({"error": "expense_date must be a valid YYYY-MM-DD date"}), 400
        try:
            parsed_date = date.fromisoformat(expense_date)
        except ValueError:
            return jsonify({"error": "expense_date must be a valid YYYY-MM-DD date"}), 400
        if parsed_date.isoformat() != expense_date:
            return jsonify({"error": "expense_date must be a valid YYYY-MM-DD date"}), 400
        if not Category.query.get(category_id):
            return jsonify({"error": "invalid category"}), 400
        e = Expense(
            category_id=category_id,
            amount=str(amount),
            description=description[:512],
            expense_date=parsed_date,
        )
        db.session.add(e)
        db.session.commit()
        return (
            jsonify(
                {
                    "id": e.id,
                    "category_id": e.category_id,
                    "amount": str(e.amount),
                    "description": e.description,
                    "expense_date": e.expense_date.isoformat(),
                }
            ),
            201,
        )

    @app.route("/api/expenses/<eid>", methods=["DELETE"])
    def delete_expense(eid):
        eid = _positive_int(eid)
        if eid is None:
            return jsonify({"error": "invalid expense id"}), 400
        e = Expense.query.get(eid)
        if not e:
            return jsonify({"error": "not found"}), 404
        e.is_deleted = 1
        db.session.commit()
        return jsonify({"ok": True})

    @app.route("/api/reports/monthly", methods=["GET"])
    def report_monthly():
        year = request.args.get("year", type=int)
        month = request.args.get("month", type=int)
        today = datetime.utcnow().date()
        if year is None:
            year = today.year
        if month is None:
            month = today.month
        start = date(year, month, 1)
        last_day = monthrange(year, month)[1]
        end = date(year, month, last_day)
        active = Expense.query.filter(
            Expense.expense_date >= start,
            Expense.expense_date <= end,
            Expense.is_deleted == 0,
        ).all()
        by_cat = {}
        for e in active:
            try:
                amount = float(e.amount)
            except (TypeError, ValueError, OverflowError):
                continue
            if not math.isfinite(amount):
                continue
            key = e.category_id
            if key not in by_cat:
                by_cat[key] = {"category_id": key, "category_name": e.category.name if e.category else "", "total": 0.0}
            by_cat[key]["total"] += amount
        series = [
            {"category_name": v["category_name"], "total": v["total"]}
            for v in by_cat.values()
        ]
        return jsonify(
            {
                "year": year,
                "month": month,
                "by_category": series,
                "category_totals_for_chart": [{"name": x["category_name"], "amt": x["total"]} for x in series],
            }
        )

    @app.route("/api/reports/monthly-trend", methods=["GET"])
    def report_monthly_trend():
        now = datetime.utcnow().date()
        buckets = []
        for i in range(5, -1, -1):
            total_months = now.year * 12 + now.month - 1 - i
            y, m = total_months // 12, total_months % 12 + 1
            start = date(y, m, 1)
            last = monthrange(y, m)[1]
            ed = date(y, m, last)
            rows = Expense.query.filter(
                Expense.expense_date >= start,
                Expense.expense_date <= ed,
                Expense.is_deleted == 0,
            ).all()
            s = 0.0
            for row in rows:
                try:
                    amount = float(row.amount)
                except (TypeError, ValueError, OverflowError):
                    continue
                if math.isfinite(amount):
                    s += amount
            buckets.append({"period": f"{y}-{m:02d}", "spend": s})
        return jsonify({"trend_rows": buckets})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
