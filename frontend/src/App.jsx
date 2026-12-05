import React, { useCallback, useEffect, useState } from "react";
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

function getLocalDateString() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function App() {
  const [categories, setCategories] = useState([]);
  const [expenses, setExpenses] = useState([]);
  const [page, setPage] = useState(1);
  const [perPage] = useState(10);
  const [total, setTotal] = useState(0);
  const [monthlyByCat, setMonthlyByCat] = useState([]);
  const [trendData, setTrendData] = useState([]);
  const [chartError, setChartError] = useState(null);
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [form, setForm] = useState({
    category_id: "",
    amount: "",
    description: "",
    expense_date: "",
  });
  const [catName, setCatName] = useState("");
  const [catMsg, setCatMsg] = useState("");
  const [msg, setMsg] = useState("");

  const loadCategories = useCallback(async () => {
    try {
      const r = await fetch(`${API}/categories`);
      if (!r.ok) {
        throw new Error(`Failed to load categories (${r.status})`);
      }
      const data = await r.json();
      setCategories(Array.isArray(data) ? data : []);
    } catch (e) {
      setCatMsg(String(e.message || e));
    }
  }, []);

  const loadExpenses = useCallback(async () => {
    try {
      const r = await fetch(
        `${API}/expenses?page=${page}&per_page=${perPage}`
      );
      if (!r.ok) {
        const j = await r.json().catch(() => ({}));
        throw new Error(j.error || `Failed to load expenses (${r.status})`);
      }
      const data = await r.json();
      setExpenses(Array.isArray(data.items) ? data.items : []);
      setTotal(Number(data.total) || 0);
    } catch (e) {
      setMsg(String(e.message || e));
    }
  }, [page, perPage]);

  const loadMonthlyReport = useCallback(async () => {
    if (!Number.isInteger(year) || !Number.isInteger(month) || month < 1 || month > 12) {
      return;
    }
    try {
      const r = await fetch(
        `${API}/reports/monthly?year=${year}&month=${month}`
      );
      if (!r.ok) {
        const j = await r.json().catch(() => ({}));
        throw new Error(j.error || `Failed to load monthly report (${r.status})`);
      }
      const data = await r.json();
      setMonthlyByCat(
        Array.isArray(data.category_totals_for_chart)
          ? data.category_totals_for_chart
          : []
      );
    } catch (e) {
      setMsg(String(e.message || e));
    }
  }, [year, month]);

  const loadTrend = useCallback(async () => {
    setChartError(null);
    try {
      const r = await fetch(`${API}/reports/monthly-trend`);
      if (!r.ok) {
        const j = await r.json().catch(() => ({}));
        throw new Error(j.error || `Failed to load trend (${r.status})`);
      }
      const data = await r.json();
      const rows = Array.isArray(data.trend_rows) ? data.trend_rows : [];
      const series = rows.map((row) => ({
        month: row.period,
        total: Number(row.spend) || 0,
      }));
      setTrendData(series);
    } catch (e) {
      setChartError(String(e.message || e));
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

  const totalPages = Math.max(1, Math.ceil(total / perPage));

  useEffect(() => {
    if (page > totalPages) {
      setPage(totalPages);
    }
  }, [page, totalPages]);

  const addCategory = async (e) => {
    e.preventDefault();
    setCatMsg("");
    const trimmed = catName.trim();
    if (!trimmed) {
      setCatMsg("Category name is required");
      return;
    }
    try {
      const r = await fetch(`${API}/categories`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: trimmed }),
      });
      if (r.ok) {
        setCatName("");
        loadCategories();
      } else {
        const j = await r.json().catch(() => ({}));
        setCatMsg(j.error || "Failed to add category");
      }
    } catch (err) {
      setCatMsg(String(err.message || err));
    }
  };

  const removeCategory = async (id) => {
    setCatMsg("");
    try {
      const r = await fetch(`${API}/categories/${id}`, { method: "DELETE" });
      if (r.ok) {
        loadCategories();
      } else {
        const j = await r.json().catch(() => ({}));
        setCatMsg(j.error || "Failed to delete category");
      }
    } catch (err) {
      setCatMsg(String(err.message || err));
    }
  };

  const addExpense = async (e) => {
    e.preventDefault();
    setMsg("");

    if (!form.category_id) {
      setMsg("Please select a category");
      return;
    }
    const parsedAmount = Number(form.amount);
    if (!form.amount.trim() || !Number.isFinite(parsedAmount) || parsedAmount <= 0) {
      setMsg("Amount must be a positive number");
      return;
    }

    const dateStr = form.expense_date || getLocalDateString();
    try {
      const r = await fetch(`${API}/expenses`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category_id: Number(form.category_id),
          amount: form.amount.trim(),
          description: form.description.trim(),
          expense_date: dateStr,
        }),
      });
      if (r.ok) {
        setForm((f) => ({
          ...f,
          amount: "",
          description: "",
          expense_date: "",
        }));
        loadExpenses();
        loadMonthlyReport();
        loadTrend();
      } else {
        const j = await r.json().catch(() => ({}));
        setMsg(j.error || "Failed to add expense");
      }
    } catch (err) {
      setMsg(String(err.message || err));
    }
  };

  const removeExpense = async (id) => {
    setMsg("");
    try {
      const r = await fetch(`${API}/expenses/${id}`, { method: "DELETE" });
      if (!r.ok) {
        const j = await r.json().catch(() => ({}));
        setMsg(j.error || "Failed to delete expense");
        return;
      }
      loadExpenses();
      loadMonthlyReport();
      loadTrend();
    } catch (err) {
      setMsg(String(err.message || err));
    }
  };

  const pageTotal = expenses.reduce((a, e) => a + (Number(e.amount) || 0), 0);

  return (
    <>
      <h1>Personal expense tracker</h1>

      <div className="card">
        <h2>Categories</h2>
        <form onSubmit={addCategory} className="row">
          <div className="field">
            <label htmlFor="cat-name">Name</label>
            <input
              id="cat-name"
              value={catName}
              onChange={(e) => setCatName(e.target.value)}
              placeholder="Food"
            />
          </div>
          <button type="submit">Add category</button>
        </form>
        {catMsg && <div className="error">{catMsg}</div>}
        {categories.length === 0 ? (
          <p className="muted">No categories yet.</p>
        ) : (
          <div className="category-list">
            {categories.map((c) => (
              <span key={c.id} className="category-chip">
                {c.name}
                <button
                  type="button"
                  className="chip-delete"
                  aria-label={`Delete ${c.name}`}
                  title={`Delete ${c.name}`}
                  onClick={() => removeCategory(c.id)}
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="card">
        <h2>Add expense</h2>
        <form onSubmit={addExpense}>
          <div className="row">
            <div className="field">
              <label htmlFor="exp-cat">Category</label>
              <select
                id="exp-cat"
                value={form.category_id}
                onChange={(e) =>
                  setForm((f) => ({ ...f, category_id: e.target.value }))
                }
              >
                <option value="">—</option>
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
            <div style={{ flex: 1, maxWidth: "100%" }}>
              <label htmlFor="exp-desc">Description</label>
              <input
                id="exp-desc"
                style={{ maxWidth: "100%" }}
                value={form.description}
                onChange={(e) =>
                  setForm((f) => ({ ...f, description: e.target.value }))
                }
                placeholder="Optional"
              />
            </div>
            <button type="submit">Add expense</button>
          </div>
        </form>
        {msg && <div className="error">{msg}</div>}
      </div>

      <div className="card">
        <h2>Reporting — {year}-{String(month).padStart(2, "0")}</h2>
        <div className="row">
          <div className="field">
            <label htmlFor="rep-year">Year</label>
            <input
              id="rep-year"
              type="number"
              min={1900}
              max={9999}
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
            />
          </div>
          <div className="field">
            <label htmlFor="rep-month">Month</label>
            <input
              id="rep-month"
              type="number"
              min={1}
              max={12}
              value={month}
              onChange={(e) => setMonth(Number(e.target.value))}
            />
          </div>
        </div>
        <p className="muted">
          Sum on this page: <strong>{pageTotal.toFixed(2)}</strong>
        </p>
        {monthlyByCat.length === 0 ? (
          <div className="empty-state">No expenses recorded for this month.</div>
        ) : (
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthlyByCat} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#38444d" />
                <XAxis dataKey="name" stroke="#8b98a5" />
                <YAxis stroke="#8b98a5" />
                <Tooltip
                  contentStyle={{ background: "#1a1f26", border: "1px solid #38444d" }}
                />
                <Bar dataKey="amt" fill="#1d9bf0" name="Total" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="card">
        <h2>Monthly trend (6 months)</h2>
        {chartError && <div className="error">{chartError}</div>}
        {!chartError && trendData.length === 0 && (
          <div className="empty-state">No trend data available.</div>
        )}
        {!chartError && trendData.length > 0 && (
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trendData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#38444d" />
                <XAxis dataKey="month" stroke="#8b98a5" />
                <YAxis stroke="#8b98a5" />
                <Tooltip
                  contentStyle={{ background: "#1a1f26", border: "1px solid #38444d" }}
                />
                <Bar dataKey="total" fill="#7856ff" name="Spend" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="card">
        <h2>Expenses (paginated)</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Category</th>
                <th>Amount</th>
                <th>Note</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {expenses.length === 0 ? (
                <tr>
                  <td colSpan={5} className="empty-state">
                    No expenses recorded yet.
                  </td>
                </tr>
              ) : (
                expenses.map((e) => (
                  <tr key={e.id}>
                    <td>{e.expense_date}</td>
                    <td>{e.category_name}</td>
                    <td>{Number(e.amount).toFixed(2)}</td>
                    <td>{e.description}</td>
                    <td>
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
        </div>
      </div>
    </>
  );
}

export default App;
