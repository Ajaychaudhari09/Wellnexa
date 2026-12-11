import { createHmac, timingSafeEqual } from 'node:crypto';

const classroomOrigin = 'https://wellnexa-college-demo.onrender.com';
const gateCookie = 'wn_college_access';
const grantCookie = 'wn_exam_launch';
const MAX_GRANT_SECONDS = 48 * 3600;
const cookieNames = new Set([gateCookie, 'wn_access', 'wn_refresh']);
const supported = new Set(['status','auth','demo','health','doctors','appointments','doctor','account','education']);
const mutations = new Set(['POST','PUT','PATCH','DELETE']);
const baseHeaders = {'cache-control':'no-store', 'referrer-policy':'no-referrer', 'x-robots-tag':'noindex, nofollow'};
const fail = (status=404) => new Response(null, {status, headers:baseHeaders});

export function validGrant(ticket, key, now = Math.floor(Date.now() / 1000)) {
  if (typeof key !== 'string' || !/^[0-9a-f]{64}$/.test(key)) return false;
  const match = /^(\d{10})\.([0-9a-f]{64})$/.exec(ticket || '');
  if (!match || +match[1] < now || +match[1] > now + MAX_GRANT_SECONDS) return false;
  const sig = createHmac('sha256', Buffer.from(key, 'hex')).update('wellnexa-vercel-classroom-v1:' + match[1]).digest();
  return timingSafeEqual(sig, Buffer.from(match[2], 'hex'));
}

function cookies(raw = '') {
  return new Map(raw.split(/; */).flatMap(part => {
    const pair = /^([a-z_]+)=([A-Za-z0-9._-]+)$/.exec(part);
    return pair ? [[pair[1], pair[2]]] : [];
  }));
}
const enabled = env => env.WELLNEXA_VERCEL_CLASSROOM === '1' && env.VERCEL_ENV === 'preview';
const allowPath = parts => parts?.length && supported.has(parts[0]) &&
  parts.every(part => /^[A-Za-z0-9._-]+$/.test(part) && part !== '.' && part !== '..');

export async function admit(request, env = process.env, upstream = fetch) {
  if (!enabled(env)) return fail();
  const queryTicket = new URL(request.url).searchParams.get('ticket');
  const jar = cookies(request.headers.get('cookie') || '');
  const ticket = queryTicket ?? jar.get(grantCookie);
  if (queryTicket === null) {
    if (!validGrant(ticket, env.WELLNEXA_CLASSROOM_LINK_SECRET)) {
      return new Response(`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>WellNexa exam demo</title><main style="font:1rem/1.5 system-ui;color:#102e49;max-width:34rem;margin:15vh auto;padding:1rem">
<h1>Open your private exam link first</h1><p>Use the full WellNexa exam link in this browser once. After that, the Demo button on the live site opens Patient and Doctor demos without a code.</p>
<p><a href="https://wellnexa-health.vercel.app/workspace">Back to WellNexa</a></p></main></html>`,
        {status:401, headers:{...baseHeaders,'content-type':'text/html; charset=utf-8'}});
    }
    const gateExpiry = Number(jar.get(gateCookie)?.split('.')[0]);
    if (gateExpiry > Math.floor(Date.now() / 1000)) {
      return new Response(null,{status:303,headers:{...baseHeaders,location:'/workspace'}});
    }
  }
  const code = env.WELLNEXA_CLASSROOM_ACCESS_CODE;
  if (!validGrant(ticket, env.WELLNEXA_CLASSROOM_LINK_SECRET) || !/^[A-Za-z0-9_-]{24,128}$/.test(code || '')) return fail();
  try {
    const response = await upstream(classroomOrigin+'/demo-access', {
      method:'POST', redirect:'manual', cache:'no-store',
      headers:{origin: classroomOrigin, 'content-type':'application/x-www-form-urlencoded'},
      body:new URLSearchParams({code}), signal:AbortSignal.timeout(30_000),
    });
    const raw = response.headers.getSetCookie().find(v => v.startsWith(gateCookie+'='));
    const gate = /^wn_college_access=(\d{10}\.[0-9a-f]{64});/.exec(raw || '');
    if (response.status !== 303 || !gate) return fail(502);
    const now = Math.floor(Date.now() / 1000);
    const grantSeconds = Number(ticket.split('.')[0]) - now;
    const gateSeconds = Number(gate[1].split('.')[0]) - now;
    if (grantSeconds <= 0 || gateSeconds <= 0) return fail(401);
    const responseHeaders = new Headers({...baseHeaders,location:'/workspace'});
    for (const [name,value,seconds] of [[gateCookie,gate[1],Math.min(gateSeconds,grantSeconds)],[grantCookie,ticket,grantSeconds]]) {
      responseHeaders.append('set-cookie', name+'='+value+'; Path=/; Max-Age='+seconds+'; Secure; HttpOnly; SameSite=Lax');
    }
    return new Response(null,{status:303,headers:responseHeaders});
  } catch { return fail(503); }
}

export async function proxy(request, parts, env = process.env, upstream = fetch) {
  if (!enabled(env) || !allowPath(parts)) return fail();
  const jar=cookies(request.headers.get('cookie') || '');
  if (!validGrant(jar.get(grantCookie), env.WELLNEXA_CLASSROOM_LINK_SECRET) || !jar.has(gateCookie)) return fail(401);
  const url = new URL(request.url);
  if (mutations.has(request.method) && (request.headers.get('origin') !== url.origin || request.headers.get('x-wellnexa-request') !== '1')) return fail(403);
  if (parts[0] === 'account' && parts.length === 1 && request.method === 'DELETE') return fail();
  const remote = new URL('/api/' + parts.map(encodeURIComponent).join('/'), classroomOrigin);
  remote.search = url.search;
  const requestHeaders = new Headers({'x-wellnexa-request':'1'});
  if (mutations.has(request.method)) requestHeaders.set('origin', classroomOrigin);
  for (const n of ['content-type','accept','authorization']) {
    const v=request.headers.get(n); if(v) requestHeaders.set(n,v);
  }
  requestHeaders.set('cookie', [...jar].filter(([n]) => cookieNames.has(n)).map(([n,v]) => n+'='+v).join('; '));
  try {
    const response = await upstream(remote, {
      method:request.method, redirect:'manual', cache:'no-store', headers:requestHeaders,
      body:mutations.has(request.method) ? await request.arrayBuffer() : undefined,
      signal:AbortSignal.timeout(45_000),
    });
    if (response.status >= 300 && response.status < 400) return fail(502);
    const out = new Headers(baseHeaders);
    for (const n of ['content-type','content-disposition','x-wellnexa-refresh']) {
      const v=response.headers.get(n); if(v) out.set(n,v);
    }
    for (const v of response.headers.getSetCookie()) {
      if (!/^wn_(?:access|refresh)=/.test(v) || /;\s*domain=/i.test(v)) continue;
      out.append('set-cookie', v.replace(/;\s*SameSite=[^;]+/i,'') + '; SameSite=Strict; Secure');
    }
    return new Response(response.body,{status:response.status,headers:out});
  } catch {return fail(503);}
}
