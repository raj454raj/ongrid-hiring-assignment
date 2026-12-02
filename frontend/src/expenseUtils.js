export function sumExpenseAmounts(expenses) {
  if (!Array.isArray(expenses)) return 0;

  return expenses.reduce((total, expense) => {
    const rawAmount = expense?.amount;
    if (
      (typeof rawAmount !== "number" && typeof rawAmount !== "string") ||
      (typeof rawAmount === "string" && rawAmount.trim() === "")
    ) {
      return total;
    }

    const amount = Number(rawAmount);
    return Number.isFinite(amount) ? total + amount : total;
  }, 0);
}
