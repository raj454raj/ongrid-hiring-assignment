import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";

const API = "/api";
const PER_PAGE = 10;
const AMOUNT_RE = /^\d+(\.\d{1,2})?$/;
const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

const moneyFormat = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const formatMoney = (n) => moneyFormat.format(Number(n) || 0);

const tooltipProps = {
  contentStyle: { background: "#1a1f26", border: "1px solid #38444d", borderRadius: 8 },
  labelStyle: { color: "#e7e9ea" },
  itemStyle: { color: "#e7e9ea" },
  cursor: { fill: "rgba(139, 152, 165, 0.1)" },
  formatter: (value) => formatMoney(value),
};

function localToday() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

async function api(path, options = {}) {
  const r = await fetch(`${API}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Request failed (${r.status})`);
  return data;
}

function App() {
  const now = new Date();
  const [categories, setCategories] = useState([]);
  const [expenses, setExpenses] = useState([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [monthlyByCat, setMonthlyByCat] = useState([]);
  const [monthTotal, setMonthTotal] = useState(0);
  const [trendData, setTrendData] = useState([]);
  const [year, setYear] = useState(String(now.getFullYear()));
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [form, setForm] = useState({
    category_id: "",
    amount: "",
    description: "",
    expense_date: localToday(),
  });
  const [catName, setCatName] = useState("");
  const [catError, setCatError] = useState("");
  const [formError, setFormError] = useState("");
  const [listError, setListError] = useState("");
  const [reportError, setReportError] = useState("");
  const [trendError, setTrendError] = useState("");
  const [saving, setSaving] = useState(false);
  const reportRequest = useRef(0);

  const yearNum = Number(year);
  const validYear = Number.isInteger(yearNum) && yearNum >= 1900 && yearNum <= 9999;

  const loadCategories = useCallback(async () => {
    try {
      const data = await api("/categories");
      setCategories(Array.isArray(data) ? data : []);
    } catch (e) {
      setCatError(e.message);
    }
  }, []);

  const loadExpenses = useCallback(async () => {
    try {
      const data = await api(`/expenses?page=${page}&per_page=${PER_PAGE}`);
      setExpenses(data.items || []);
      setTotal(data.total || 0);
      setListError("");
    } catch (e) {
      setListError(e.message);
    }
  }, [page]);

  const loadMonthlyReport = useCallback(async () => {
    if (!validYear) return;
    const requestId = ++reportRequest.current;
    try {
      const data = await api(`/reports/monthly?year=${yearNum}&month=${month}`);
      if (requestId !== reportRequest.current) return;
      setMonthlyByCat(data.category_totals_for_chart || []);
      setMonthTotal(data.total || 0);
      setReportError("");
    } catch (e) {
      if (requestId === reportRequest.current) setReportError(e.message);
    }
  }, [validYear, yearNum, month]);

  const loadTrend = useCallback(async () => {
    const today = new Date();
    try {
      const data = await api(
        `/reports/monthly-trend?year=${today.getFullYear()}&month=${today.getMonth() + 1}`
      );
      setTrendData(data.trend_rows || []);
      setTrendError("");
    } catch (e) {
      setTrendError(e.message);
    }
  }, []);

  useEffect(() => {
    loadCategories();
  }, [loadCategories]);
  useEffect(() => {
    loadExpenses();
  }, [loadExpenses]);
  useEffect(() => {
    loadMonthlyReport();
  }, [loadMonthlyReport]);
  useEffect(() => {
    loadTrend();
  }, [loadTrend]);

  const totalPages = Math.max(1, Math.ceil(total / PER_PAGE));
  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  const refreshExpenseViews = () => {
    loadExpenses();
    loadMonthlyReport();
    loadTrend();
  };

  const addCategory = async (e) => {
    e.preventDefault();
    setCatError("");
    const name = catName.trim();
    if (!name) {
      setCatError("Enter a category name.");
      return;
    }
    try {
      await api("/categories", { method: "POST", body: JSON.stringify({ name }) });
      setCatName("");
      loadCategories();
    } catch (err) {
      setCatError(err.message);
    }
  };

  const removeCategory = async (c) => {
    setCatError("");
    try {
      await api(`/categories/${c.id}`, { method: "DELETE" });
      if (String(form.category_id) === String(c.id)) {
        setForm((f) => ({ ...f, category_id: "" }));
      }
      loadCategories();
    } catch (err) {
      setCatError(`Cannot delete "${c.name}": ${err.message}`);
    }
  };

  const addExpense = async (e) => {
    e.preventDefault();
    setFormError("");
    const amount = form.amount.trim();
    if (!form.category_id) {
      setFormError("Choose a category.");
      return;
    }
    if (!AMOUNT_RE.test(amount) || Number(amount) <= 0) {
      setFormError("Enter a positive amount with at most 2 decimal places.");
      return;
    }
    setSaving(true);
    try {
      await api("/expenses", {
        method: "POST",
        body: JSON.stringify({
          category_id: Number(form.category_id),
          amount,
          description: form.description.trim(),
          expense_date: form.expense_date || localToday(),
        }),
      });
      setForm((f) => ({ ...f, amount: "", description: "" }));
      refreshExpenseViews();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const removeExpense = async (id) => {
    try {
      await api(`/expenses/${id}`, { method: "DELETE" });
      refreshExpenseViews();
    } catch (err) {
      setListError(err.message);
    }
  };

  const pageTotal = expenses.reduce((sum, e) => sum + Number(e.amount), 0);
  const periodLabel = `${MONTHS[month - 1]} ${validYear ? yearNum : year}`;

  return (
    <>
      <header className="page-header">
        <h1>Personal expense tracker</h1>
      </header>

      <div className="grid">
        <section className="card">
          <h2>Categories</h2>
          <form onSubmit={addCategory} className="row">
            <div className="field">
              <label htmlFor="cat-name">Name</label>
              <input
                id="cat-name"
                value={catName}
                maxLength={128}
                onChange={(e) => setCatName(e.target.value)}
                placeholder="Food"
              />
            </div>
            <button type="submit">Add category</button>
          </form>
          {categories.length ? (
            <ul className="chips">
              {categories.map((c) => (
                <li key={c.id} className="chip">
                  {c.name}
                  <button
                    type="button"
                    className="chip-remove"
                    aria-label={`Delete category ${c.name}`}
                    title="Delete category"
                    onClick={() => removeCategory(c)}
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No categories yet.</p>
          )}
          {catError && <div className="error">{catError}</div>}
        </section>

        <section className="card">
          <h2>Add expense</h2>
          <form onSubmit={addExpense}>
            <div className="row">
              <div className="field">
                <label htmlFor="exp-category">Category</label>
                <select
                  id="exp-category"
                  value={form.category_id}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, category_id: e.target.value }))
                  }
                >
                  <option value="">Select…</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="exp-amount">Amount</label>
                <input
                  id="exp-amount"
                  type="text"
                  inputMode="decimal"
                  value={form.amount}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, amount: e.target.value }))
                  }
                  placeholder="12.50"
                />
              </div>
              <div className="field">
                <label htmlFor="exp-date">Date</label>
                <input
                  id="exp-date"
                  type="date"
                  value={form.expense_date}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, expense_date: e.target.value }))
                  }
                />
              </div>
            </div>
            <div className="row">
              <div className="field field-grow">
                <label htmlFor="exp-desc">Description</label>
                <input
                  id="exp-desc"
                  maxLength={512}
                  value={form.description}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, description: e.target.value }))
                  }
                  placeholder="Optional"
                />
              </div>
              <button type="submit" disabled={saving}>
                {saving ? "Adding…" : "Add expense"}
              </button>
            </div>
          </form>
          {formError && <div className="error">{formError}</div>}
        </section>

        <section className="card">
          <h2>Reporting — {periodLabel}</h2>
          <div className="row">
            <div className="field field-sm">
              <label htmlFor="rep-year">Year</label>
              <input
                id="rep-year"
                type="number"
                min={1900}
                max={9999}
                value={year}
                onChange={(e) => setYear(e.target.value)}
              />
            </div>
            <div className="field field-sm">
              <label htmlFor="rep-month">Month</label>
              <select
                id="rep-month"
                value={month}
                onChange={(e) => setMonth(Number(e.target.value))}
              >
                {MONTHS.map((name, i) => (
                  <option key={name} value={i + 1}>
                    {name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {!validYear && <div className="error">Enter a year between 1900 and 9999.</div>}
          {reportError && <div className="error">{reportError}</div>}
          <p className="muted">
            Total for {periodLabel}: <strong>{formatMoney(monthTotal)}</strong>
          </p>
          {monthlyByCat.length ? (
            <div className="chart-wrap">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={monthlyByCat} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#38444d" />
                  <XAxis dataKey="name" stroke="#8b98a5" />
                  <YAxis stroke="#8b98a5" />
                  <Tooltip {...tooltipProps} />
                  <Bar dataKey="amt" fill="#1d9bf0" name="Total" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="muted empty">No expenses recorded for {periodLabel}.</p>
          )}
        </section>

        <section className="card">
          <h2>Monthly trend (6 months)</h2>
          {trendError ? (
            <div className="error">{trendError}</div>
          ) : (
            <div className="chart-wrap">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trendData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#38444d" />
                  <XAxis dataKey="period" stroke="#8b98a5" />
                  <YAxis stroke="#8b98a5" />
                  <Tooltip {...tooltipProps} />
                  <Bar dataKey="spend" fill="#7856ff" name="Spend" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="card span-full">
          <h2>Expenses (paginated)</h2>
          {listError && <div className="error">{listError}</div>}
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Category</th>
                  <th className="num">Amount</th>
                  <th>Note</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {expenses.length ? (
                  expenses.map((e) => (
                    <tr key={e.id} className="expense-row">
                      <td className="nowrap date">{e.expense_date}</td>
                      <td className="category">{e.category_name}</td>
                      <td className="num">{formatMoney(e.amount)}</td>
                      <td className="note">{e.description}</td>
                      <td className="actions">
                        <button
                          type="button"
                          className="danger"
                          onClick={() => removeExpense(e.id)}
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={5} className="muted empty">
                      No expenses yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <div className="pager">
            <button
              type="button"
              className="ghost"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              Prev
            </button>
            <span className="muted">
              Page {page} / {totalPages} (total {total})
            </span>
            <button
              type="button"
              className="ghost"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
            <span className="muted page-sum">
              Sum on this page: <strong>{formatMoney(pageTotal)}</strong>
            </span>
          </div>
        </section>
      </div>
    </>
  );
}

export default App;
