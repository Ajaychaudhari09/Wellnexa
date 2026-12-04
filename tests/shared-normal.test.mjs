import assert from 'node:assert/strict';
import test from 'node:test';
import { checkSharedAPI, LOCAL_ORIGIN } from '../scripts/shared-normal.mjs';

const fixture = 'https://wellnexa.example.test';
function mock({ demo = false, ready = true, origin = LOCAL_ORIGIN } = {}) {
  return async (url, options) => {
    assert.equal(options.redirect, 'error');
    if (url === fixture + '/api/status') return Response.json({ ok: true, demo });
    if (url === fixture + '/ready') return Response.json({ ok: ready }, { status: ready ? 200 : 503 });
    assert.equal(url, fixture + '/api/auth/me');
    assert.equal(options.method, 'OPTIONS');
    assert.equal(options.headers.Origin, LOCAL_ORIGIN);
    return new Response(null, {status: 204, headers: {'Access-Control-Allow-Origin': origin, 'Access-Control-Allow-Credentials': 'true'}});
  };
}

test('checks normal mode, database readiness and the exact localhost allowlist', async () => {
  assert.equal(await checkSharedAPI(fixture, mock()), fixture);
  await assert.rejects(checkSharedAPI(fixture, mock({demo: true})), /normal mode/);
  await assert.rejects(checkSharedAPI(fixture, mock({ready: false})), /database readiness/);
  await assert.rejects(checkSharedAPI(fixture, mock({origin: '*'})), /ALLOWED_ORIGINS/);
});
test('rejects insecure, credential-bearing and non-origin inputs before network access', async () => {
  for (const url of [undefined, 'http://wellnexa.example.test', fixture + '/api', fixture + '?config=data', 'https://secret@wellnexa.example.test'])
    await assert.rejects(checkSharedAPI(url, () => assert.fail('should not fetch')), /NEXT_PUBLIC_API_URL/);
});
