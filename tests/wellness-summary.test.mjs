import test from 'node:test';
import assert from 'node:assert/strict';
import { weeklyCheckins, weeklyFitness } from '../frontend/src/wellness-summary.mjs';

test('weekly fitness counts synced zero but not unlogged days and honors small targets', () => {
  assert.deepEqual(weeklyFitness([null, 0, 0.1 + 0.2, 0.4, null], 0.3), {loggedDays: 3, metDays: 2, total: 0.7000000000000001});
  assert.deepEqual(weeklyFitness([null, undefined, NaN], 0.3), {loggedDays: 0, metDays: 0, total: null});
  assert.deepEqual(weeklyFitness([0, 5]), {loggedDays: 2, metDays: null, total: 5});
});

test('weekly mental check-ins count unique local dates and ignore other dates', () => {
  const days = ['2026-12-01','2026-12-02','2026-12-03','2026-12-04','2026-12-05','2026-12-06','2026-12-07'];
  assert.deepEqual(weeklyCheckins([
    {day:'2026-11-30'}, {day:'2026-12-02'}, {day:'2026-12-02'}, {day:'2026-12-07'}, {day:'2026-12-08'},
  ], days), {loggedDays:2, checkedToday:true});
  assert.deepEqual(weeklyCheckins([{day:'2026-12-06'}], days), {loggedDays:1, checkedToday:false});
  assert.deepEqual(weeklyCheckins([], days), {loggedDays:0, checkedToday:false});
});
