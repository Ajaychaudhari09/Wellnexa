import test from 'node:test';
import assert from 'node:assert/strict';
import { refreshFailure, retryableRead } from '../frontend/src/read-recovery.mjs';

test('temporary refresh failure is not reported as a signed-out session', () => {
  assert.equal(refreshFailure(401), null);
  assert.equal(refreshFailure(429).status, 429);
  assert.equal(refreshFailure(503).status, 503);
  assert.equal(refreshFailure(403).status, 503);
});
test('retry policy recovers transient reads, not invalid or unauthorized ones', () => {
  for (const status of [408, 500, 502, 503, 504]) assert.equal(retryableRead({status}), true);
  for (const status of [400, 401, 403, 404, 422, 429]) assert.equal(retryableRead({status}), false);
  assert.equal(retryableRead(new TypeError('Failed to fetch')), true);
  assert.equal(retryableRead(new SyntaxError('Not JSON')), false);
});
