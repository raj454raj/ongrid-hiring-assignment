import test from "node:test";
import assert from "node:assert/strict";
import { sumExpenseAmounts } from "../src/expenseUtils.js";

test("sums numeric and numeric-string expense amounts", () => {
  assert.equal(
    sumExpenseAmounts([{ amount: 12 }, { amount: "8.50" }, { amount: "0.5" }]),
    21,
  );
});

test("ignores missing and invalid amounts", () => {
  assert.equal(
    sumExpenseAmounts([
      { amount: "12.50" },
      {},
      { amount: null },
      { amount: "" },
      { amount: "invalid" },
      { amount: "Infinity" },
    ]),
    12.5,
  );
  assert.equal(sumExpenseAmounts(null), 0);
});
