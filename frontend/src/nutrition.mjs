// Estimates come from WellNexa's bundled per-100 g catalog, never inferred nutrients.
export const nutrientFields = [
  ['kcal', 'kcal'], ['protein', 'g protein'], ['carbs', 'g carbs'], ['fat', 'g fat'],
];

export function servingEstimate(reference, grams) {
  if (!reference || !Number.isFinite(grams) || grams < 0.1 || grams > 5000) return null;
  return Object.fromEntries(nutrientFields.map(([key]) => [
    key, typeof reference[key] === 'number' && Number.isFinite(reference[key])
      ? Number((reference[key] * grams / 100).toFixed(2)) : null,
  ]));
}

export function foodTotals(entries) {
  return Object.fromEntries(nutrientFields.map(([key]) => {
    const amounts = entries.map(item => item.nutrients?.[key]);
    return [key, amounts.every(amount => typeof amount === 'number' && Number.isFinite(amount))
      ? amounts.reduce((sum, amount) => sum + amount, 0) : null];
  }));
}
