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
export function suggestedBarcodePortion(portions, basis = portions?.basis) {
  if (!['g', 'ml'].includes(basis)) return { unit: '', portionUnit: '', amount: '' };
  if (basis !== portions?.basis || measuredAmount(1, portions?.units?.serving) === null)
    return { unit: basis, portionUnit: '', amount: '' };
  return { unit: basis, portionUnit: 'serving', amount: '1' };
}

const foodAliases = {
  'Cooked dal (lentils)': 'dal daal dhal', 'Cooked lentils': 'dal daal dhal',
  'Cooked chickpeas': 'chana garbanzo', 'Roti (whole wheat)': 'chapati chapatti phulka rotli',
  'Plain yogurt': 'curd dahi yoghurt',
  'Dal (with ghee)': 'daal dhal',
  'Idli (plain)': 'idly',
  'Upma (semolina)': 'sooji suji rava',
  'Palak paneer': 'spinach cottage cheese',
  'Vegetable biryani (with butter)': 'veg biriyani biriani',
  'Paratha (whole wheat)': 'parantha',
  'Puri': 'poori',
  'Pakora (vegetable)': 'pakoda pakodi bhajia',
  'Vada (lentil)': 'vadai wada',
  'Cucumber with peel (raw)': 'kheera', 'Cauliflower (raw)': 'gobi',
  'Red bell pepper (raw)': 'capsicum shimla mirch', 'Baked russet potato with skin': 'aloo',
};

export function foodCatalogMatches(items, query, limit = 8) {
  const term = String(query).trim().toLowerCase();
  return items.map(item => {
    const name = item.name.toLowerCase();
    const haystack = name + ' ' + (foodAliases[item.name] || '');
    return {item, rank: !term ? 0 : name === term ? 0 : name.startsWith(term) ? 1
      : term.split(/\s+/).every(word => haystack.includes(word)) ? 2 : 3};
  }).filter(result => result.rank < 3).sort((a,b) =>
    a.rank - b.rank || a.item.name.localeCompare(b.item.name)).slice(0, limit).map(result => result.item);
}

const recognizedFoods = {
  banana: 'Banana', 'granny smith': 'Apple', orange: 'Orange (raw)', broccoli: 'Broccoli (raw)',
  strawberry: 'Strawberries (raw)', cucumber: 'Cucumber with peel (raw)',
  pineapple: 'Pineapple (raw)', lemon: 'Lemon without peel (raw)', cauliflower: 'Cauliflower (raw)',
};

export function photoFoodSuggestion(result) {
  if (!result || !Number.isFinite(result.probability) || result.probability < 0.45) return '';
  return String(result.className).toLowerCase().split(',').map(label => recognizedFoods[label.trim()]).find(Boolean) || '';
}
