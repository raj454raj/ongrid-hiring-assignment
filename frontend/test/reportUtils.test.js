import test from "node:test";
import assert from "node:assert/strict";
import { mapMonthlyCategoryReport } from "../src/reportUtils.js";

test("maps monthly category API amounts to the Reporting chart value field", () => {
  assert.deepEqual(
    mapMonthlyCategoryReport({
      by_category: [{ category_name: "Food", total: 5800 }],
      category_totals_for_chart: [{ amt: 5800, name: "Food" }],
      month: 12,
      year: 2026,
    }),
    [{ name: "Food", value: 5800 }],
  );
});

test("handles missing or invalid monthly chart data safely", () => {
  assert.deepEqual(mapMonthlyCategoryReport({}), []);
  assert.deepEqual(mapMonthlyCategoryReport({ category_totals_for_chart: null }), []);
  assert.deepEqual(
    mapMonthlyCategoryReport({ category_totals_for_chart: [{ name: "Food", amt: "bad" }] }),
    [{ name: "Food", value: 0 }],
  );
});
