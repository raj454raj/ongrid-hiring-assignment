"""
Expense Tracker API — Flask + MySQL.
"""
from calendar import monthrange
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
import os

from flask import Flask, jsonify, request
from flask_cors import CORS
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from config import Config
from models import db, Category, Expense


def _parse_positive_amount(raw_amount):
    """Parse and validate a positive, finite monetary amount."""
    if raw_amount is None or isinstance(raw_amount, bool):
        return None
    try:
        dec = Decimal(str(raw_amount).strip())
    except (InvalidOperation, ValueError):
        return None
    if not dec.is_finite() or dec <= 0:
        return None
    normalized = f"{dec.quantize(Decimal('0.01'))}"
    if len(normalized) > 32:
        return None
    return normalized


def _sum_amounts(rows):
    """Sum expense amounts using Decimal to avoid float precision drift."""
    total = Decimal("0.00")
    for row in rows:
        try:
            val = Decimal(str(row.amount))
            if val.is_finite():
                total += val
        except (InvalidOperation, ValueError):
            continue
    return float(total.quantize(Decimal("0.01")))


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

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
            return jsonify({"error": "Invalid JSON body"}), 400
        name = str(data.get("name") or "").strip()
        if not name:
            return jsonify({"error": "Category name is required"}), 400
        if len(name) > 128:
            return jsonify({"error": "Category name must be 128 characters or fewer"}), 400
        existing = Category.query.filter(func.lower(Category.name) == name.lower()).first()
        if existing:
            return jsonify({"error": "Category already exists"}), 409
        c = Category(name=name)
        db.session.add(c)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({"error": "Category already exists"}), 409
        return jsonify({"id": c.id, "name": c.name}), 201

    @app.route("/api/categories/<int:cid>", methods=["DELETE"])
    def delete_category(cid):
        c = db.session.get(Category, cid)
        if not c:
            return jsonify({"error": "Category not found"}), 404
        active_count = Expense.query.filter_by(category_id=cid, is_deleted=0).count()
        if active_count > 0:
            return jsonify({"error": "Cannot delete category with active expenses"}), 409
        # Remove already soft-deleted expenses so the foreign key constraint does not fail.
        Expense.query.filter_by(category_id=cid, is_deleted=1).delete()
        db.session.delete(c)
        db.session.commit()
        return jsonify({"ok": True})

    @app.route("/api/expenses", methods=["GET"])
    def list_expenses():
        raw_page = request.args.get("page", "1")
        raw_per_page = request.args.get("per_page", "10")
        try:
            page = int(raw_page)
            per_page = int(raw_per_page)
        except (TypeError, ValueError):
            return jsonify({"error": "page and per_page must be integers"}), 400

        if page < 1 or per_page < 1:
            return jsonify({"error": "page and per_page must be positive integers"}), 400

        per_page = min(per_page, 50)
        offset = (page - 1) * per_page

        q = Expense.query.filter_by(is_deleted=0)
        total = q.count()
        rows = (
            q.order_by(Expense.expense_date.desc(), Expense.id.desc())
            .offset(offset)
            .limit(per_page)
            .all()
        )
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
            return jsonify({"error": "Invalid JSON body"}), 400

        raw_category_id = data.get("category_id")
        raw_amount = data.get("amount")
        description = data.get("description") or ""
        raw_date = data.get("expense_date")

        if raw_category_id is None or raw_amount is None or not raw_date:
            return jsonify({"error": "category_id, amount, and expense_date are required"}), 400

        try:
            category_id = int(raw_category_id)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid category_id"}), 400

        if category_id < 1 or not db.session.get(Category, category_id):
            return jsonify({"error": "Invalid category"}), 400

        normalized_amount = _parse_positive_amount(raw_amount)
        if normalized_amount is None:
            return jsonify({"error": "Amount must be a positive number"}), 400

        if not isinstance(raw_date, str):
            return jsonify({"error": "Invalid expense_date, expected YYYY-MM-DD"}), 400
        try:
            parsed_date = datetime.strptime(raw_date.strip()[:10], "%Y-%m-%d").date()
        except ValueError:
            return jsonify({"error": "Invalid expense_date, expected YYYY-MM-DD"}), 400

        e = Expense(
            category_id=category_id,
            amount=normalized_amount,
            description=str(description).strip()[:512],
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

    @app.route("/api/expenses/<int:eid>", methods=["DELETE"])
    def delete_expense(eid):
        e = db.session.get(Expense, eid)
        if not e or e.is_deleted == 1:
            return jsonify({"error": "Expense not found"}), 404
        e.is_deleted = 1
        db.session.commit()
        return jsonify({"ok": True})

    @app.route("/api/reports/monthly", methods=["GET"])
    def report_monthly():
        today = datetime.utcnow().date()
        raw_year = request.args.get("year")
        raw_month = request.args.get("month")

        if raw_year is not None:
            try:
                year = int(raw_year)
            except ValueError:
                return jsonify({"error": "Invalid year"}), 400
        else:
            year = today.year

        if raw_month is not None:
            try:
                month = int(raw_month)
            except ValueError:
                return jsonify({"error": "Invalid month"}), 400
        else:
            month = today.month

        if year < 1900 or year > 9999 or month < 1 or month > 12:
            return jsonify({"error": "year must be 1900-9999 and month must be 1-12"}), 400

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
            key = e.category_id
            if key not in by_cat:
                by_cat[key] = {
                    "category_id": key,
                    "category_name": e.category.name if e.category else "",
                    "rows": [],
                }
            by_cat[key]["rows"].append(e)

        series = [
            {"category_name": v["category_name"], "total": _sum_amounts(v["rows"])}
            for v in by_cat.values()
        ]
        return jsonify(
            {
                "year": year,
                "month": month,
                "by_category": series,
                "category_totals_for_chart": [
                    {"name": x["category_name"], "amt": x["total"]} for x in series
                ],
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
            buckets.append({"period": f"{y}-{m:02d}", "spend": _sum_amounts(rows)})
        return jsonify({"trend_rows": buckets})

    return app


if os.getenv("SKIP_DEFAULT_APP_CREATE") != "1":
    app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
