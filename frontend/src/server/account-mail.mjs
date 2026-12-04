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

export function mailTemplate(data, origin) {
  if (!data || typeof data !== 'object' || typeof data.to !== 'string' || data.to.length > 254 || !email.test(data.to)) return null;
  const keys = Object.keys(data).sort().join(',');
  const { to, kind, code, role } = data;
  if (kind === 'reset_otp' && keys === 'code,kind,to' && typeof code === 'string' && /^[0-9]{6}$/.test(code)) {
    return { to, subject: 'Your WellNexa password reset code', text: `Your WellNexa password reset code is: ${code}\n\nIt expires in 10 minutes and can be used once. If you did not request this, ignore this email.` };
  }
  if (typeof code !== 'string' || !rawToken.test(code)) return null;
  if (kind === 'reset_link' && keys === 'code,kind,to') {
    return { to, subject: 'Reset your WellNexa password', text: `Open this single-use link within 30 minutes:\n${origin}/workspace#reset=${code}\n\nIf you did not request this, ignore this email.` };
  }
  if (kind === 'verify_email' && keys === 'code,kind,role,to' && ['doctor','patient'].includes(role)) {
    const where = role === 'doctor' ? 'Professional profile' : 'Settings → Security';
    const page = role === 'doctor' ? 'profile' : 'settings';
    return { to, subject: 'Verify your WellNexa email', text: `Sign in at ${origin}/workspace#${page}, open ${where}, and select Verify email.\n\nVerification token: ${code}\n\nThis token can be used once and expires in 30 minutes.` };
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
