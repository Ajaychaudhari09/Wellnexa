import assert from 'node:assert/strict';
import {test} from 'node:test';
import {adultBmi} from '../frontend/src/adult-bmi.mjs';

test('calculates metric BMI and rejects empty, nonfinite, and out-of-range input', () => {
  assert.equal(adultBmi(159, 57.3), '22.7');
  assert.equal(adultBmi('175', '70'), '22.9');
  for (const [height, weight] of [['', 70], [0, 70], [175, ''], [-175, 70], [175, 501], [Infinity, 70], [175, 'abc']]) {
    assert.equal(adultBmi(height, weight), null);
  }
});
