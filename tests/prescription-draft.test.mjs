import assert from 'node:assert/strict';
import test from 'node:test';
import { writtenDurationEnd, writtenReminderDraft, writtenStockUnits } from '../frontend/src/prescription-draft.mjs';

test('copies explicit tablet or capsule counts, never medicine strength or cadence', () => {
  assert.deepEqual(writtenStockUnits('2 tablets'), { quantity: 2, unit: 'tablet' });
  assert.deepEqual(writtenStockUnits('1 Capsule'), { quantity: 1, unit: 'capsule' });
  for (const text of ['500 mg', '1 tablet twice daily', '1 to 2 capsules', 'as needed', '½ tablet', '', undefined])
    assert.equal(writtenStockUnits(text), null);
});
test('uses only explicitly written clock times; known daily cadence gets empty slots otherwise', () => {
  assert.deepEqual(writtenReminderDraft('Twice daily at 08:00 and 20:00'), ['08:00', '20:00']);
  assert.deepEqual(writtenReminderDraft('Twice daily at 8 AM and 8:30 p.m.'), ['08:00', '20:30']);
  assert.deepEqual(writtenReminderDraft('Twice daily at 12 AM and 12 PM'), ['00:00', '12:00']);
  assert.deepEqual(writtenReminderDraft('Twice daily at 8 and 8 PM'), ['', '']);
  assert.deepEqual(writtenReminderDraft('Twice daily at 08:00 and 8 AM'), ['', '']);
  assert.deepEqual(writtenReminderDraft('Twice daily at 8 AM and 8 PM if needed'), ['', '']);
  assert.deepEqual(writtenReminderDraft('Twice daily'), ['', '']);
  assert.deepEqual(writtenReminderDraft('Twice daily at 08:00'), ['', '']);
  assert.deepEqual(writtenReminderDraft('Twice daily at 08:00 and 08:00'), ['', '']);
  for (const text of ['As needed', 'At bedtime', 'Daily at 08:00 if needed', 'Every other day', '1-0-1'])
    assert.deepEqual(writtenReminderDraft(text), ['']);
});
test('computes inclusive day count only from a valid start and explicit whole days', () => {
  assert.equal(writtenDurationEnd('2028-02-28', '3 days'), '2028-03-01');
  assert.equal(writtenDurationEnd('2026-12-31', '1 day'), '2026-12-31');
  assert.equal(writtenDurationEnd('2026-12-31', '2 days'), '2027-01-01');
  for (const [date, text] of [['2026-02-29', '3 days'], ['2026-12-31', 'until reviewed'], ['2026-12-31', '7–10 days'], ['2026-12-31', '370 days'], ['', '7 days']])
    assert.equal(writtenDurationEnd(date, text), null);
});
