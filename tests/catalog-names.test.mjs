import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { catalogMatches, medicineBuckets } from '../frontend/src/catalog-names.mjs';

test('known ingredient aliases stay names only and unknown entries are not guessed', () => {
  const entries = JSON.parse(readFileSync(new URL('../frontend/src/rx-catalog/rx-a-f.json', import.meta.url), 'utf8'));
  assert.deepEqual(medicineBuckets('para'), ['m-r', 'a-f']);
  const [choice] = catalogMatches('medicine', 'para', entries);
  assert.deepEqual(choice, {value:'paracetamol', label:'paracetamol (acetaminophen)', rank:1});
  assert.equal(catalogMatches('medicine', 'amoxicillin', entries)[0].value, 'amoxicillin');
  assert.deepEqual(catalogMatches('medicine', 'not-a-real-ingredient-123', entries), []);
});

test('lab abbreviation resolves a test name without an inferred measurement', () => {
  assert.deepEqual(catalogMatches('lab', 'hb')[0], {value:'Hemoglobin', label:'Hemoglobin', rank:0});
  assert.equal(catalogMatches('lab', 'serum creat')[0].value, 'Creatinine');
  assert.deepEqual(catalogMatches('lab', 'x'), []);
});


test('India essential generic names are searchable without guessing combinations', () => {
  const india = JSON.parse(readFileSync(new URL('../frontend/src/rx-catalog/india-nlem-2022.json', import.meta.url), 'utf8'));
  assert.ok(india.length >= 290);
  assert.equal(catalogMatches('medicine', 'ligno', india)[0].value, 'Lignocaine');
  assert.equal(catalogMatches('medicine', '5 fluor', india)[0].value, '5-Fluorouracil');
  assert.equal(catalogMatches('medicine', 'amoxi', [...india, 'amoxicillin']).filter(x => x.value.toLowerCase() === 'amoxicillin').length, 1);
  for (const phrase of ['amoxicillin +','amoxicillin/clavulanate','amoxicillin with','amoxicillin and']) {
    assert.deepEqual(catalogMatches('medicine', phrase, india), []);
  }
});
