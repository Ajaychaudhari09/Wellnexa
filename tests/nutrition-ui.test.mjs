import { test } from 'node:test';
import assert from 'node:assert/strict';
import { foodTotals, servingEstimate } from '../frontend/src/nutrition.mjs';

test('uses the catalog per 100 g rather than rounding an NLP portion twice', () => {
  const reference = {kcal: 89, protein: 1.1, carbs: 22.8, fat: 0.3};
  assert.deepEqual(servingEstimate(reference, 175.5), {
    kcal: 156.19, protein: 1.93, carbs: 40.01, fat: 0.53,
  });
});

test('rejects invalid portions and keeps missing nutrients unknown', () => {
  for (const invalid of [0, -1, 0.05, 5000.1, NaN, Infinity]) {
    assert.equal(servingEstimate({kcal: 0}, invalid), null);
  }
  assert.deepEqual(servingEstimate({kcal: 0, protein: 0.2}, 100), {
    kcal: 0, protein: 0.2, carbs: null, fat: null,
  });
  assert.equal(servingEstimate(null, 100), null);
});

test('partial daily nutrition does not silently treat an unknown nutrient as zero', () => {
  assert.deepEqual(foodTotals([
    {nutrients: {kcal: 80, protein: 0, fat: 0.2}},
    {nutrients: {kcal: 120, protein: 1.3, carbs: 2.1, fat: 0.3}},
  ]), {kcal: 200, protein: 1.3, carbs: null, fat: 0.5});
  assert.deepEqual(foodTotals([]), {kcal: 0, protein: 0, carbs: 0, fat: 0});
});

test('formats nutrition units distinctly and validates converted portions', async () => {
  const { measuredAmount, portionText } = await import('../frontend/src/nutrition.mjs');
  assert.equal(measuredAmount(.5, 250), 125);
  assert.equal(measuredAmount(2, 15), 30);
  assert.equal(measuredAmount(.2, NaN), null);
  assert.equal(measuredAmount(100, 250), null);
  assert.equal(portionText(.5, 'cup'), '0.5 cups');
  assert.equal(portionText(125, 'ml'), '125 mL');
});

test('barcode draft uses only an explicitly known serving without claiming it was eaten', async () => {
  const { suggestedBarcodePortion } = await import('../frontend/src/nutrition.mjs');
  assert.deepEqual(suggestedBarcodePortion({ basis: 'ml', units: { serving: 250 } }), { unit: 'ml', portionUnit: 'serving', amount: '1' });
  assert.deepEqual(suggestedBarcodePortion({ basis: 'g', units: { slice: 15 } }), { unit: 'g', portionUnit: '', amount: '' });
  assert.deepEqual(suggestedBarcodePortion(null), { unit: '', portionUnit: '', amount: '' });
  assert.deepEqual(suggestedBarcodePortion({ basis: "g", units: { serving: 30 } }, null), { unit: "", portionUnit: "", amount: "" });
  assert.deepEqual(suggestedBarcodePortion(null, "ml"), { unit: "ml", portionUnit: "", amount: "" });
});

test('search finds local aliases and ranks exact catalog matches first', async () => {
  const {foodCatalogMatches} = await import('../frontend/src/nutrition.mjs');
  const foods = ['Cooked dal (lentils)', 'Cooked lentils', 'Plain yogurt', 'Roti (whole wheat)', 'Paneer'].map(name => ({name}));
  assert.equal(foodCatalogMatches(foods, '  DAHI ')[0].name, 'Plain yogurt');
  assert.equal(foodCatalogMatches(foods, 'whole wheat')[0].name, 'Roti (whole wheat)');
  assert.equal(foodCatalogMatches(foods, 'paneer')[0].name, 'Paneer');
  assert.equal(foodCatalogMatches(foods, 'unlisted food').length, 0);
});

test('photo suggestions use only a supported top label with clear confidence', async () => {
  const {photoFoodSuggestion} = await import('../frontend/src/nutrition.mjs');
  assert.equal(photoFoodSuggestion({className:'cucumber, cuke', probability:0.95}), 'Cucumber with peel (raw)');
  assert.equal(photoFoodSuggestion({className:'banana', probability:0.22}), '');
  assert.equal(photoFoodSuggestion({className:'plate', probability:0.95}), '');
  assert.equal(photoFoodSuggestion({className:'banana', probability:NaN}), '');
});

test('search finds prepared Indian recipe variants without conflating plain ingredients', async () => {
  const {foodCatalogMatches} = await import('../frontend/src/nutrition.mjs');
  const foods = ['Idli (plain)', 'Cooked dal (lentils)', 'Dal (with ghee)', 'Paneer', 'Palak paneer',
    'Puri', 'Pakora (vegetable)', 'Vegetable biryani (with butter)'].map(name => ({name}));
  assert.equal(foodCatalogMatches(foods, 'idly')[0].name, 'Idli (plain)');
  assert.equal(foodCatalogMatches(foods, 'dal with ghee')[0].name, 'Dal (with ghee)');
  assert.equal(foodCatalogMatches(foods, 'palak paneer')[0].name, 'Palak paneer');
  assert.equal(foodCatalogMatches(foods, 'paneer')[0].name, 'Paneer');
  assert.equal(foodCatalogMatches(foods, 'veg biriyani')[0].name, 'Vegetable biryani (with butter)');
  assert.equal(foodCatalogMatches(foods, 'pakoda')[0].name, 'Pakora (vegetable)');
  assert.deepEqual(foodCatalogMatches(foods, 'chicken biryani'), []);
});
