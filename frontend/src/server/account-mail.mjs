import { createHmac, timingSafeEqual } from 'node:crypto';

const path = '/api/internal/account-mail';
const maxBytes = 2048;
const email = /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z0-9]{2,63}$/i;
const hexKey = /^[a-f0-9]{64}$/;
const rawToken = /^[a-zA-Z0-9_-]{43}$/;

function reply(status) {
  return Response.json({ ok: status === 200 }, { status, headers: { 'Cache-Control': 'no-store' } });
}

async function readSmallBody(request) {
  const stream = request.body?.getReader();
  if (!stream) return Buffer.alloc(0);
  let size = 0;
  const chunks = [];
  try {
    for (;;) {
      const { value, done } = await stream.read();
      if (done) return Buffer.concat(chunks);
      size += value.byteLength;
      if (size > maxBytes) {
        await stream.cancel();
        return null;
      }
      chunks.push(value);
    }
  } finally {
    stream.releaseLock();
  }
}

// This layout only receives static copy, the validated origin and ASCII tokens.
function layout(title, copy, expiry, { url, label, code, reminder = false } = {}) {
  const action = url ? '<p style="margin:24px 0"><a href="' + url + '" style="display:inline-block;background:#155caa;color:#fff;padding:13px 20px;border-radius:8px;font-weight:bold;text-decoration:none">' + label + '</a></p>' : '';
  const token = code ? '<p style="font-family:monospace;background:#e8f4ff;border-radius:8px;padding:14px;overflow-wrap:anywhere;word-break:break-all">' + code + '</p>' : '';
  const footer = reminder ? 'Your reminder details stay in your account.' :
    'If you didn’t request this, ignore this email. Never share your link, code or token.';
  return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>' +
    '<body style="margin:0;padding:24px 12px;background:#f3f8fd;font-family:Arial,sans-serif;color:#102e49">' +
    '<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center">' +
    '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#fff;border:1px solid #cdddf0;border-radius:12px"><tr>' +
    '<td style="padding:26px;text-align:left;line-height:1.55"><p style="margin:0;color:#155caa;font-size:18px;font-weight:bold">WellNexa</p>' +
    '<h1 style="font-size:25px;line-height:1.2">' + title + '</h1><p>' + copy + '</p>' + action + token +
    (expiry ? '<p>' + expiry + '</p>' : '') + '<p style="font-size:14px;color:#46647b">' + footer + '</p>' +
    '</td></tr></table></td></tr></table></body></html>';
}

export function mailTemplate(data, origin) {
  if (!data || typeof data !== 'object' || typeof data.to !== 'string' || data.to.length > 254 || !email.test(data.to)) return null;
  const keys = Object.keys(data).sort().join(',');
  const { to, kind, code, role } = data;
  if (kind === 'reset_otp' && keys === 'code,kind,to' && typeof code === 'string' && /^[0-9]{6}$/.test(code)) {
    return { to, subject: 'Your WellNexa password reset code',
      text: 'Your WellNexa password reset code is: ' + code + '\n\nIt expires in 10 minutes and can be used once. If you did not request this, ignore this email.',
      html: layout('Reset your password', 'Enter this code in the WellNexa password reset screen.', 'This single-use code expires in 10 minutes.', { code }) };
  }
  if (kind === 'reminder' && keys === 'code,kind,to' && code === '') {
    const url = origin + '/workspace#reminders';
    return { to, subject: 'WellNexa reminder',
      text: 'A reminder is now due. Sign in to WellNexa to view it: ' + url,
      html: layout('Your WellNexa reminder', 'A reminder is now due. Sign in to view it.', '', { url, label: 'Open reminders', reminder: true }) };
  }
  if (typeof code !== 'string' || !rawToken.test(code)) return null;
  if (kind === 'reset_link' && keys === 'code,kind,to') {
    const url = origin + '/workspace#reset=' + code;
    return { to, subject: 'Reset your WellNexa password',
      text: 'Open this single-use link within 30 minutes:\n' + url + '\n\nIf you did not request this, ignore this email.',
      html: layout('Reset your password', 'Open WellNexa to choose a new password.', 'This single-use link expires in 30 minutes.', { url, label: 'Reset password' }) };
  }
  if (kind === 'verify_email' && keys === 'code,kind,role,to' && ['doctor','patient'].includes(role)) {
    const where = role === 'doctor' ? 'Professional profile' : 'Settings → Security';
    const page = role === 'doctor' ? 'profile' : 'settings';
    const url = origin + '/workspace#verify-email=' + code;
    return { to, subject: 'Verify your WellNexa email',
      text: 'Verify your email to use WellNexa’s health features:\n' + url +
        '\n\nSign in to the account you registered and confirm. Or open ' + origin + '/workspace#' + page + ', go to ' + where +
        ', and enter this token.\n\nVerification token: ' + code +
        '\n\nThis token expires in 30 minutes and can be used once. If you did not request this, ignore this email.',
      html: layout('Verify your email', 'Verify your address to unlock WellNexa’s health features. Sign in to your WellNexa account and confirm, or paste the token below in ' + where + '.',
        'This single-use token expires in 30 minutes.', { url, label: 'Open WellNexa to verify', code }) };
  }
  return null;
}

export async function handleAccountMail(request, { key, origin, user, appPassword, send, clock = Date.now }) {
  if (typeof key !== 'string' || !hexKey.test(key)) return reply(503);
  const timestamp = request.headers.get('x-wellnexa-mail-time') || '';
  const signature = request.headers.get('x-wellnexa-mail-signature') || '';
  if (!/^\d{10}$/.test(timestamp) || !hexKey.test(signature) || Math.abs(Math.floor(clock() / 1000) - Number(timestamp)) > 45) return reply(401);
  if ((request.headers.get('content-type') || '').split(';')[0] !== 'application/json') return reply(415);
  let body;
  try { body = await readSmallBody(request); } catch { return reply(400); }
  if (!body) return reply(413);
  const expected = createHmac('sha256', Buffer.from(key, 'hex')).update(`WellNexa:mail:v1:${path}:POST:${timestamp}:`).update(body).digest();
  if (!timingSafeEqual(expected, Buffer.from(signature, 'hex'))) return reply(401);
  let frontend;
  try { frontend = new URL(origin); } catch { return reply(503); }
  if (frontend.protocol !== 'https:' || frontend.origin !== origin || typeof user !== 'string' || !email.test(user)
    || typeof appPassword !== 'string' || !/^[a-zA-Z0-9]{16}$/.test(appPassword)) return reply(503);
  let payload;
  try { payload = JSON.parse(body.toString('utf8')); } catch { return reply(400); }
  const mail = mailTemplate(payload, frontend.origin);
  if (!mail) return reply(400);
  try {
    if (!(await send({ ...mail, from: { name: 'WellNexa', address: user } }, user, appPassword))) return reply(502);
  } catch {
    return reply(502);
  }
  return reply(200);
}
