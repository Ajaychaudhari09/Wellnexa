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

export function portionText(amount, unit) {
  if (unit === 'g' || unit === 'ml') return amount + ' ' + (unit === 'ml' ? 'mL' : unit);
  return amount + ' ' + unit + (Number(amount) === 1 ? '' : 's');
}

export function measuredAmount(amount, factor) {
  if (!Number.isFinite(amount) || amount <= 0 || !Number.isFinite(factor) || factor <= 0) return null;
  const base = Math.round((amount * factor + Number.EPSILON) * 1000) / 1000;
  return base >= 0.1 && base <= 5000 ? base : null;
}

// Prefill only an explicit serving printed by the catalog, not a guessed amount eaten.
export function suggestedBarcodePortion(portions) {
  const basis = portions?.basis;
  if (!['g', 'ml'].includes(basis) || measuredAmount(1, portions?.units?.serving) === null)
    return { unit: '', portionUnit: '', amount: '' };
  return { unit: basis, portionUnit: 'serving', amount: '1' };
}
