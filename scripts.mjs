import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('.', import.meta.url));
const MODES = {
  demo: { database: 'wellnexa_demo', host: '127.0.0.1', port: 55432, smtp: 1025, inbox: 8025 },
  normal: { database: 'wellnexa_normal', host: 'localhost', port: 55433, smtp: 1026, inbox: 8026 },
};

export function selectPython(env = process.env, exists = existsSync, platform = process.platform) {
  if (env.WELLNEXA_PYTHON) return env.WELLNEXA_PYTHON;
  const windows = '.venv\\Scripts\\python.exe';
  const posix = '.venv/bin/python';
  const paths = platform === 'win32' ? [windows, posix] : [posix, windows];
  return paths.find(exists) || 'python';
}

function localDatabase(mode, env) {
  const { database, port } = MODES[mode];
  const prefix = `WELLNEXA_LOCAL_${mode.toUpperCase()}_DB`;
  let raw = env[`${prefix}_URL`];
  if (!raw) {
    const password = env[`${prefix}_PASSWORD`] || (mode === 'demo' ? 'synthetic-demo-only' : '');
    if (!password) throw new Error(`Set ${prefix}_PASSWORD or ${prefix}_URL for normal mode.`);
    raw = `postgresql://${database}:${encodeURIComponent(password)}@127.0.0.1:${port}/${database}`;
  }

  // libpq can choose a second host from URI options or environment variables.
  // Reject all URI options except sslmode=disable and remove PG* below.
  let parsed;
  try {
    parsed = new URL(raw);
  } catch {
    throw new Error(`${prefix}_URL is not a valid PostgreSQL URL.`);
  }
  if (!['postgresql:', 'postgres:'].includes(parsed.protocol)
      || !['127.0.0.1', '[::1]'].includes(parsed.hostname)
      || parsed.pathname !== `/${database}` || !parsed.username || parsed.hash
      || (parsed.search && parsed.search !== '?sslmode=disable')) {
    throw new Error(`${prefix}_URL must target the loopback database ${database}; remote hosts and connection overrides are refused.`);
  }
  parsed.protocol = 'postgresql:';
  parsed.search = '?sslmode=disable';
  return parsed.toString();
}

export function localConfiguration(mode, env = process.env) {
  if (!Object.hasOwn(MODES, mode)) throw new Error('Use demo or normal local mode.');
  if (/^(true|1)$/i.test(env.RENDER ?? '') || [env.WELLNEXA_ENV, env.ENVIRONMENT].some((item) => /^production$/i.test(item ?? ''))) {
    throw new Error('The local launcher cannot run in a hosted or production environment.');
  }
  const { host, smtp, inbox } = MODES[mode];
  const url = localDatabase(mode, env);
  const web = `http://${host}:3000`;
  const api = `http://${host}:8000`;
  // The server and browser never inherit ambient database/cloud/mail/token
  // configuration. The Python server also skips the repository .env loader.
  const common = Object.fromEntries(Object.entries(env).filter(([key]) =>
    !/^(PG|WELLNEXA_|NEXT_PUBLIC_|SUPABASE_|PLAYWRIGHT_|EMAIL_|MAILPIT_|RESEND_|GMAIL_|GEMINI_|JWT_|POSTGRES_|PYTHONPATH$|PYTHONHOME$|PGOPTIONS$|DATABASE_URL$|DIRECT_URL$|FRONTEND_URL$|ALLOWED_ORIGINS$|NODE_ENV$|PORT$|HOST$|RENDER$)/i.test(key)));
  const backendEnv = {
    ...common,
    WELLNEXA_LOCAL_LAUNCH: '1',
    WELLNEXA_ENV: 'development',
    ENVIRONMENT: 'local',
    WELLNEXA_DEMO: mode === 'demo' ? '1' : '0',
    WELLNEXA_STATE: resolve(ROOT, '.state', mode),
    DATABASE_URL: url,
    WELLNEXA_MIGRATION_URL: url,
    WELLNEXA_PUBLIC_URL: api,
    FRONTEND_URL: web,
    ALLOWED_ORIGINS: web,
    EMAIL_PROVIDER: 'mailpit',
    MAILPIT_HOST: '127.0.0.1',
    MAILPIT_PORT: String(smtp),
    WELLNEXA_OCR_LANG: env.WELLNEXA_LOCAL_OCR_LANG || 'eng',
  };
  if (env.WELLNEXA_LOCAL_ENABLE_ADMIN !== undefined) {
    if (!['0', '1'].includes(env.WELLNEXA_LOCAL_ENABLE_ADMIN)) throw new Error('WELLNEXA_LOCAL_ENABLE_ADMIN must be 0 or 1.');
    backendEnv.WELLNEXA_ENABLE_ADMIN = env.WELLNEXA_LOCAL_ENABLE_ADMIN;
  }
  if (mode === 'normal' && env.WELLNEXA_LOCAL_ADMIN_EMAIL && env.WELLNEXA_LOCAL_ADMIN_PASSWORD) {
    backendEnv.WELLNEXA_ADMIN_EMAIL = env.WELLNEXA_LOCAL_ADMIN_EMAIL;
    backendEnv.WELLNEXA_ADMIN_PASSWORD = env.WELLNEXA_LOCAL_ADMIN_PASSWORD;
  }
  if (env.WELLNEXA_LOCAL_OLLAMA_MODEL) backendEnv.WELLNEXA_OLLAMA_MODEL = env.WELLNEXA_LOCAL_OLLAMA_MODEL;
  const frontendEnv = {
    ...common,
    NEXT_PUBLIC_API_URL: api,
    // Empty explicit overrides prevent Next from restoring values in frontend/.env.local.
    NEXT_PUBLIC_SUPABASE_URL: '',
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: '',
    NEXT_PUBLIC_SUPABASE_ANON_KEY: '',
  };
  return { api, web, mailbox: `http://127.0.0.1:${inbox}`, backendEnv, frontendEnv };
}

export function createLauncher({ process: proc = process, spawnFn = spawn, spawnSyncFn = spawnSync,
  exists = existsSync, logger = console } = {}) {
  return function run(args = proc.argv.slice(2)) {
    let config;
    try {
      if (args.length > 1) throw new Error('Use npm run dev:demo or npm run dev:normal.');
      config = localConfiguration(args[0] ?? 'normal', proc.env);
    } catch (error) {
      logger.error(error.message);
      proc.exitCode = 1;
      return [];
    }
    const python = selectPython(proc.env, (path) => exists(resolve(ROOT, path)), proc.platform);
    if (!exists(resolve(ROOT, 'node_modules/next/dist/bin/next'))) {
      logger.error('Next.js is not installed. Run npm ci first.');
      proc.exitCode = 1;
      return [];
    }
    const { backendEnv, frontendEnv, api, web, mailbox } = config;
    const options = { cwd: ROOT, stdio: 'inherit' };
    const migrated = spawnSyncFn(python, ['-m', 'alembic', 'upgrade', 'head'], { ...options, env: backendEnv });
    if (migrated?.status !== 0) {
      logger.error('Local migration failed. Check the local PostgreSQL instance and its credentials; no app was started.');
      proc.exitCode = migrated?.status ?? 1;
      return [];
    }
    // The migration URL is not needed by either server.
    delete backendEnv.WELLNEXA_MIGRATION_URL;
    const children = [];
    let stopping = false;
    const shutdown = (code, signal) => {
      if (stopping) return;
      stopping = true;
      proc.exitCode = code;
      for (const child of children) {
        try { child.kill(signal); } catch {}
      }
      proc.off('SIGINT', onInterrupt);
      proc.off('SIGTERM', onTerminate);
    };
    const onInterrupt = () => shutdown(130, 'SIGINT');
    const onTerminate = () => shutdown(143, 'SIGTERM');
    for (const [command, commandArgs, env] of [
      [python, ['-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8000', '--no-access-log'], backendEnv],
      [proc.execPath, ['node_modules/next/dist/bin/next', 'dev', 'frontend', '-H', '127.0.0.1', '-p', '3000'], frontendEnv],
    ]) {
      try {
        const child = spawnFn(command, commandArgs, { ...options, env });
        children.push(child);
        child.on('error', (error) => {
          logger.error(`Local service failed to start: ${error.message}`);
          shutdown(1, 'SIGTERM');
        });
        child.on('exit', (code) => shutdown(code ?? 1, 'SIGTERM'));
      } catch (error) {
        logger.error(`Local service failed to start: ${error.message}`);
        shutdown(1, 'SIGTERM');
        return children;
      }
    }
    proc.on('SIGINT', onInterrupt);
    proc.on('SIGTERM', onTerminate);
    logger.log(`Local ${args[0] ?? 'normal'} mode: ${web} (FastAPI ${api}; Mailpit ${mailbox})`);
    return children;
  };
}

export const run = createLauncher();
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) run();
