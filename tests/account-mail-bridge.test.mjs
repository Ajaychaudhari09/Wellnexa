import assert from 'node:assert/strict';
import { createHmac } from 'node:crypto';
import test from 'node:test';
import { handleAccountMail } from '../frontend/src/server/account-mail.mjs';

const path = '/api/internal/account-mail';
const now = 1796356400;
const key = 'ef'.repeat(32);
const origin = 'https://wellnexa.example.test';
const to = 'fixture@example.test';
const code = 'a'.repeat(43);
function fixture(send) {
  return {key, origin, user: 'sender@example.test', appPassword:'a'.repeat(16), clock: () => now * 1000, send};
}
function request(data, {time = now, signingKey = key, tweak = false} = {}) {
  const plain = JSON.stringify(data);
  const mac = createHmac('sha256', Buffer.from(signingKey, 'hex')).update(`WellNexa:mail:v1:${path}:POST:${time}:`).update(plain).digest('hex');
  return new Request(origin + path, { method: 'POST', body: plain + (tweak ? ' ' : ''),
    headers: {'Content-Type':'application/json', 'X-WellNexa-Mail-Time': String(time), 'X-WellNexa-Mail-Signature':mac} });
}
test('server-authenticated requests send only WellNexa verification and reset templates', async () => {
  const messages = [];
  const cfg = fixture(async mail => Boolean(messages.push(mail)));
  for (const data of [{to, kind:'verify_email', code, role:'doctor'}, {to,kind:'reset_otp',code:'123456'}, {to,kind:'reset_link',code}]) {
    const result = await handleAccountMail(request(data), cfg);
    assert.equal(result.status, 200);
    assert.equal(result.headers.get('cache-control'), 'no-store');
    assert.deepEqual(await result.json(), { ok: true });
  }
  assert.match(messages[0].text, /wellnexa\.example\.test\/workspace#profile/);
  assert.match(messages[0].html, /workspace#verify-email=/);
  assert.match(messages[0].html, /Professional profile/);
  assert.match(messages[1].html, /123456/);
  assert.match(messages[1].text, /123456/);
  assert.match(messages[2].text, /workspace#reset=/);
  assert.deepEqual(messages[0].from, {name:'WellNexa',address:'sender@example.test'});
});
test('rejects stale, forged, tampered, oversized, header-injected and free-form mail without sending', async () => {
  const cfg = fixture(() => assert.fail('must not send'));
  const data = { to, kind:'reset_otp',code:'123456' };
  for (const req of [request(data, {time: now-46}), request(data, {signingKey:'ff'.repeat(32)}), request(data,{tweak:true})]) {
    assert.equal((await handleAccountMail(req,cfg)).status, 401);
  }
  for (const input of [{...data,subject:'spam'}, {...data, to:to+'\r\nBcc: other@example.test'}, {...data,code:'not-an-otp'}]) {
    assert.equal((await handleAccountMail(request(input),cfg)).status, 400);
  }
  assert.equal((await handleAccountMail(request({...data,code:'b'.repeat(3000)}),cfg)).status, 413);
});
test('does not disclose provider rejection or report SMTP acceptance when delivery fails', async () => {
  const req = request({to,kind:'reset_otp',code:'123456'});
  const r = await handleAccountMail(req,fixture(() => {throw new Error('secret-looking SMTP data');}));
  assert.equal(r.status,502);
  assert.deepEqual(await r.json(),{ok:false});
});
test('allows only generic authenticated reminder mail with no health-detail payload', async () => {
  const messages = [];
  const cfg = fixture(async mail => Boolean(messages.push(mail)));
  const result = await handleAccountMail(request({to,kind:'reminder',code:''}),cfg);
  assert.equal(result.status,200);
  assert.equal(messages[0].subject,'WellNexa reminder');
  assert.match(messages[0].text,/workspace#reminders/);
  assert.equal((await handleAccountMail(request({to,kind:'reminder',code:'appointment detail'}),cfg)).status,400);
  assert.equal((await handleAccountMail(request({to,kind:'reminder',code:'',title:'private'}),cfg)).status,400);
  assert.equal(messages.length,1);
});
