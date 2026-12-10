"""
Expense Tracker API — Flask + MySQL.
"""
from datetime import datetime, date
from calendar import monthrange
from decimal import Decimal, InvalidOperation

from flask import Flask, jsonify, request
from flask_cors import CORS
from sqlalchemy import func
from werkzeug.exceptions import HTTPException

from config import Config
from models import db, Category, Expense

MAX_PER_PAGE = 50
MAX_AMOUNT = Decimal("9999999999.99")
TWO_PLACES = Decimal("0.01")
PERIOD_ERROR = "year must be 1900-9999 and month 1-12"


def money(value):
    return float(Decimal(value or 0).quantize(TWO_PLACES))


def parse_amount(raw):
    try:
        amount = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError):
        return None
    if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
        return None
    if amount != amount.quantize(TWO_PLACES):
        return None
    return amount.quantize(TWO_PLACES)


def parse_date(raw):
    try:
        return datetime.strptime(str(raw)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def valid_period(year, month):
    return 1900 <= year <= 9999 and 1 <= month <= 12


def month_bounds(year, month):
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])


def active_expenses():
    return Expense.query.filter(Expense.is_deleted == 0)


def serialize_expense(e):
    return {
        "id": e.id,
        "category_id": e.category_id,
        "category_name": e.category.name if e.category else "",
        "amount": f"{e.amount:.2f}",
        "description": e.description or "",
        "expense_date": e.expense_date.isoformat() if e.expense_date else None,
    }


def error(message, status=400):
    return jsonify({"error": message}), status


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    CORS(app)

    with app.app_context():
        db.create_all()

    @app.errorhandler(HTTPException)
    def handle_http_error(exc):
        return error(exc.description, exc.code)

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc):
        app.logger.exception("Unhandled error")
        db.session.rollback()
        return error("internal server error", 500)

    @app.route("/api/categories", methods=["GET"])
    def list_categories():
        rows = Category.query.order_by(Category.name).all()
        return jsonify([{"id": c.id, "name": c.name} for c in rows])

    @app.route("/api/categories", methods=["POST"])
    def create_category():
        data = request.get_json(silent=True) or {}
        name = str(data.get("name") or "").strip()
        if not name:
            return error("name required")
        if len(name) > 128:
            return error("name must be at most 128 characters")
        if Category.query.filter_by(name=name).first():
            return error("category already exists", 409)
        c = Category(name=name)
        db.session.add(c)
        db.session.commit()
        return jsonify({"id": c.id, "name": c.name}), 201

    @app.route("/api/categories/<int:cid>", methods=["DELETE"])
    def delete_category(cid):
        c = db.session.get(Category, cid)
        if not c:
            return error("not found", 404)
        if active_expenses().filter(Expense.category_id == cid).count():
            return error("category has expenses; delete them first", 409)
        # Soft-deleted rows still reference the category through a NOT NULL FK.
        Expense.query.filter_by(category_id=cid).delete(synchronize_session=False)
        db.session.delete(c)
        db.session.commit()
        return jsonify({"ok": True})

    @app.route("/api/expenses", methods=["GET"])
    def list_expenses():
        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 10, type=int)
        if page < 1 or not 1 <= per_page <= MAX_PER_PAGE:
            return error(f"page must be >= 1 and per_page between 1 and {MAX_PER_PAGE}")
        q = active_expenses()
        total = q.count()
        rows = (
            q.order_by(Expense.expense_date.desc(), Expense.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
            .all()
        )
        return jsonify(
            {
                "items": [serialize_expense(e) for e in rows],
                "page": page,
                "per_page": per_page,
                "total": total,
            }
        )

    @app.route("/api/expenses", methods=["POST"])
    def create_expense():
        data = request.get_json(silent=True) or {}
        try:
            category_id = int(data.get("category_id"))
        except (TypeError, ValueError):
            return error("valid category_id required")
        amount = parse_amount(data.get("amount"))
        if amount is None:
            return error("amount must be a positive number with at most 2 decimal places")
        expense_date = parse_date(data.get("expense_date"))
        if expense_date is None:
            return error("expense_date must be YYYY-MM-DD")
        if not db.session.get(Category, category_id):
            return error("invalid category")
        e = Expense(
            category_id=category_id,
            amount=amount,
            description=str(data.get("description") or "").strip()[:512],
            expense_date=expense_date,
        )
        db.session.add(e)
        db.session.commit()
        return jsonify(serialize_expense(e)), 201

    @app.route("/api/expenses/<int:eid>", methods=["DELETE"])
    def delete_expense(eid):
        e = db.session.get(Expense, eid)
        if not e or e.is_deleted:
            return error("not found", 404)
        e.is_deleted = 1
        db.session.commit()
        return jsonify({"ok": True})

    @app.route("/api/reports/monthly", methods=["GET"])
    def report_monthly():
        today = date.today()
        year = request.args.get("year", today.year, type=int)
        month = request.args.get("month", today.month, type=int)
        if not valid_period(year, month):
            return error(PERIOD_ERROR)
        start, end = month_bounds(year, month)
        rows = (
            db.session.query(Category.id, Category.name, func.sum(Expense.amount))
            .join(Expense, Expense.category_id == Category.id)
            .filter(
                Expense.expense_date >= start,
                Expense.expense_date <= end,
                Expense.is_deleted == 0,
            )
            .group_by(Category.id, Category.name)
            .order_by(Category.name)
            .all()
        )
        series = [
            {"category_id": cid, "category_name": name, "total": money(total)}
            for cid, name, total in rows
        ]
        return jsonify(
            {
                "year": year,
                "month": month,
                "total": money(sum((total for _, _, total in rows), Decimal(0))),
                "by_category": series,
                "category_totals_for_chart": [{"name": x["category_name"], "amt": x["total"]} for x in series],
            }
        )

    @app.route("/api/reports/monthly-trend", methods=["GET"])
    def report_monthly_trend():
        today = date.today()
        year = request.args.get("year", today.year, type=int)
        month = request.args.get("month", today.month, type=int)
        if not valid_period(year, month):
            return error(PERIOD_ERROR)
        buckets = []
        for i in range(5, -1, -1):
            total_months = year * 12 + month - 1 - i
            y, m = total_months // 12, total_months % 12 + 1
            start, end = month_bounds(y, m)
            spend = (
                db.session.query(func.sum(Expense.amount))
                .filter(
                    Expense.expense_date >= start,
                    Expense.expense_date <= end,
                    Expense.is_deleted == 0,
                )
                .scalar()
            )
            buckets.append({"period": f"{y}-{m:02d}", "spend": money(spend)})
        return jsonify({"trend_rows": buckets})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
