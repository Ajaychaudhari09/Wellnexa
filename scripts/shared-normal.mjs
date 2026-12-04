import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const LOCAL_ORIGIN = 'http://localhost:3000';

export async function checkSharedAPI(raw, request = fetch) {
  let api;
  try { api = new URL(raw); } catch {}
  if (api?.protocol !== 'https:' || api.username || api.password || api.pathname !== '/' || api.search || api.hash) {
    throw new Error('Set NEXT_PUBLIC_API_URL in this terminal to the approved HTTPS Render origin with no path.');
  }
  const options = { redirect: 'error', signal: AbortSignal.timeout(20_000) };
  const [status, ready, cors] = await Promise.all([
    request(api.origin + '/api/status', options),
    request(api.origin + '/ready', options),
    request(api.origin + '/api/auth/me', {
      ...options, method: 'OPTIONS', headers: {
        Origin: LOCAL_ORIGIN, 'Access-Control-Request-Method': 'GET', 'Access-Control-Request-Headers': 'X-WellNexa-Request',
      },
    }),
  ]).catch(() => { throw new Error('Could not reach the configured API. Confirm the Render service and deployment.'); });
  const mode = await status.json().catch(() => null);
  const database = await ready.json().catch(() => null);
  if (!status.ok || mode?.ok !== true || mode.demo !== false || !ready.ok || database?.ok !== true) {
    throw new Error('The API has not confirmed both normal mode and database readiness. No local frontend was started.');
  }
  if (!cors.ok || cors.headers.get('Access-Control-Allow-Origin') !== LOCAL_ORIGIN
      || cors.headers.get('Access-Control-Allow-Credentials') !== 'true') {
    throw new Error('Render must allow http://localhost:3000 explicitly in ALLOWED_ORIGINS. Keep the existing public frontend origin.');
  }
  return api.origin;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  try {
    if (process.env.RENDER || process.env.VERCEL) throw new Error('Use the shared frontend launcher on your local computer only.');
    const api = await checkSharedAPI(process.env.NEXT_PUBLIC_API_URL);
    const env = { ...Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^(?:NEXT_PUBLIC_)?GEMINI_|^WELLNEXA_GEMINI_/i.test(key))), NEXT_PUBLIC_API_URL: api, WELLNEXA_SAME_ORIGIN_AUTH: '1' };
    const child = spawn(process.execPath, ['node_modules/next/dist/bin/next', 'dev', 'frontend', '-H', '127.0.0.1', '-p', '3000'], { stdio: 'inherit', env });
    child.on('error', () => { process.exitCode = 1; console.error('Could not start Next.js. Run npm ci first.'); });
    child.on('exit', (status, signal) => { process.exitCode = status ?? (signal === 'SIGINT' ? 130 : 1); });
    console.log(`WellNexa shared accounts: ${LOCAL_ORIGIN} (uses live accounts and records)`);
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
