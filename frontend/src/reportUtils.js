export function mapMonthlyCategoryReport(data) {
  const rows = Array.isArray(data?.category_totals_for_chart)
    ? data.category_totals_for_chart
    : [];

  return rows.map((row) => {
    const amount = Number(row?.amt);
    return {
      name: row?.name ?? "",
      value: Number.isFinite(amount) ? amount : 0,
    };
  });
}
