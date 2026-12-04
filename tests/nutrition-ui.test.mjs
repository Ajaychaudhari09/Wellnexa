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
