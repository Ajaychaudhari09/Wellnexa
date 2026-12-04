import { test } from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { selectPython, createLauncher, localConfiguration } from '../scripts.mjs';

test('explicit WELLNEXA_PYTHON wins', () => {
  const executable = 'C:\\tools\\my python\\python.exe';
  assert.equal(selectPython({ WELLNEXA_PYTHON: executable }, () => false, 'win32'), executable);
});

test('uses the appropriate platform venv path and falls back to Python', () => {
  assert.equal(selectPython({}, (x) => x === '.venv\\Scripts\\python.exe', 'win32'), '.venv\\Scripts\\python.exe');
  assert.equal(selectPython({}, (x) => x === '.venv/bin/python', 'linux'), '.venv/bin/python');
  assert.equal(selectPython({}, () => false, 'win32'), 'python');
});

test('demo and normal use different local databases, cookie hosts, and state', () => {
  const demo = localConfiguration('demo', {});
  const normal = localConfiguration('normal', { WELLNEXA_LOCAL_NORMAL_DB_PASSWORD: 'local-only-demo-check' });
  assert.equal(demo.backendEnv.WELLNEXA_DEMO, '1');
  assert.equal(normal.backendEnv.WELLNEXA_DEMO, '0');
  assert.notEqual(demo.backendEnv.WELLNEXA_STATE, normal.backendEnv.WELLNEXA_STATE);
  assert.equal(demo.backendEnv.DATABASE_URL, 'postgresql://wellnexa_demo:synthetic-demo-only@127.0.0.1:55432/wellnexa_demo?sslmode=disable');
  assert.equal(normal.backendEnv.DATABASE_URL, 'postgresql://wellnexa_normal:local-only-demo-check@127.0.0.1:55433/wellnexa_normal?sslmode=disable');
  assert.notEqual(new URL(demo.web).hostname, new URL(normal.web).hostname);
  assert.equal(demo.backendEnv.EMAIL_PROVIDER, 'mailpit');
  assert.notEqual(demo.backendEnv.MAILPIT_PORT, normal.backendEnv.MAILPIT_PORT);
  assert.notEqual(demo.mailbox, normal.mailbox);
  assert.throws(() => localConfiguration('normal', {}), /NORMAL_DB_PASSWORD/);
});

test('refuses hosted mode, remote and wrong databases, or indirect database host overrides', () => {
  const normal = (value) => localConfiguration('normal', { WELLNEXA_LOCAL_NORMAL_DB_URL: value });
  assert.throws(() => localConfiguration('demo', { RENDER: 'true' }), /hosted/);
  assert.throws(() => localConfiguration('demo', { WELLNEXA_ENV: 'production' }), /production/);
  assert.throws(() => normal('postgresql://user@db.example.invalid/wellnexa_normal'), /loopback/);
  assert.throws(() => normal('postgresql://user@127.0.0.1/wellnexa_demo'), /loopback/);
  assert.throws(() => normal('postgresql://user@127.0.0.1/wellnexa_normal?host=db.example.invalid'), /loopback/);
  assert.throws(() => normal('postgresql://user@localhost/wellnexa_normal'), /loopback/);
  assert.equal(normal('postgresql://user@[::1]/wellnexa_normal').backendEnv.DATABASE_URL,
    'postgresql://user@[::1]/wellnexa_normal?sslmode=disable');
});

test('ambient production secrets and DB options are not forwarded to local processes', () => {
  const normal = localConfiguration('normal', {
    WELLNEXA_LOCAL_NORMAL_DB_URL: 'postgresql://localuser:secret@127.0.0.1/wellnexa_normal',
    DATABASE_URL: 'not-this-db', WELLNEXA_MIGRATION_URL: 'not-this-migration-db',
    PGHOSTADDR: 'not-this-host', SUPABASE_SERVICE_ROLE_KEY: 'not-this-key',
    WELLNEXA_DATA_KEY: 'not-this-key', RESEND_API_KEY: 'not-this-key', GEMINI_API_KEY: 'not-this-key',
    WELLNEXA_LOCAL_ENABLE_ADMIN: '0',
    NEXT_PUBLIC_SUPABASE_URL: 'not-this-project', WELLNEXA_ADMIN_EMAIL: 'not-this-admin',
    WELLNEXA_LOCAL_ADMIN_EMAIL: 'operator@example.test', WELLNEXA_LOCAL_ADMIN_PASSWORD: 'local-only',
  });
  for (const key of ['PGHOSTADDR', 'SUPABASE_SERVICE_ROLE_KEY', 'WELLNEXA_DATA_KEY', 'RESEND_API_KEY', 'GEMINI_API_KEY', 'WELLNEXA_ENABLE_ADMIN']) {
    assert.equal(normal.backendEnv[key], key === 'WELLNEXA_ENABLE_ADMIN' ? '0' : undefined);
    assert.equal(normal.frontendEnv[key], undefined);
  }
  assert.equal(normal.backendEnv.WELLNEXA_LOCAL_LAUNCH, '1');
  assert.equal(normal.backendEnv.WELLNEXA_MIGRATION_URL, normal.backendEnv.DATABASE_URL);
  assert.equal(normal.frontendEnv.DATABASE_URL, undefined);
  assert.equal(normal.frontendEnv.NEXT_PUBLIC_SUPABASE_URL, '');
  assert.equal(normal.backendEnv.WELLNEXA_ADMIN_EMAIL, 'operator@example.test');
  assert.equal(localConfiguration('demo', { WELLNEXA_LOCAL_ADMIN_EMAIL: 'operator@example.test',
    WELLNEXA_LOCAL_ADMIN_PASSWORD: 'local-only' }).backendEnv.WELLNEXA_ADMIN_EMAIL, undefined);
});

function harness(status = 0) {
  const proc = Object.assign(new EventEmitter(), {
    argv: ['node', 'scripts.mjs', 'demo'], execPath: 'node', platform: 'linux', env: {},
  });
  const calls = [];
  const stopped = [];
  const run = createLauncher({ process: proc, exists: () => true, logger: { error() {}, log() {} },
    spawnFn(command, args, options) {
      calls.push({ command, args, env: options.env });
      return Object.assign(new EventEmitter(), { kill: (signal) => stopped.push(signal) });
    },
    spawnSyncFn(command, args, options) {
      calls.push({ command, args, env: { ...options.env } });
      return { status };
    },
  });
  return { proc, run, calls, stopped };
}

test('runs migrations before starting FastAPI and Next.js, and binds both locally', () => {
  const { run, calls } = harness();
  assert.equal(run().length, 2);
  assert.deepEqual(calls[0].args, ['-m', 'alembic', 'upgrade', 'head']);
  assert.equal(calls[0].env.WELLNEXA_MIGRATION_URL, calls[0].env.DATABASE_URL);
  assert.deepEqual(calls[1].args.slice(0, 3), ['-m', 'uvicorn', 'backend.main:app']);
  assert.equal(calls[1].env.WELLNEXA_MIGRATION_URL, undefined);
  assert.deepEqual(calls[2].args.slice(0, 3), ['node_modules/next/dist/bin/next', 'dev', 'frontend']);
  assert.ok(calls.slice(1).every(({ args }) => args.includes('127.0.0.1')));
});

test('failed migration starts neither service', () => {
  const { run, calls, proc } = harness(7);
  assert.deepEqual(run(), []);
  assert.equal(calls.length, 1);
  assert.equal(proc.exitCode, 7);
});

test('service launch error stops both children', () => {
  const { run, stopped, proc } = harness();
  const [api] = run();
  api.emit('error', new Error('spawn ENOENT'));
  assert.deepEqual(stopped, ['SIGTERM', 'SIGTERM']);
  assert.equal(proc.exitCode, 1);
});

test('service exit preserves failure status and stops children', () => {
  const { run, stopped, proc } = harness();
  const [api] = run();
  api.emit('exit', 8);
  assert.deepEqual(stopped, ['SIGTERM', 'SIGTERM']);
  assert.equal(proc.exitCode, 8);
});

test('Ctrl+C shuts both children down', () => {
  const { run, stopped, proc } = harness();
  run();
  proc.emit('SIGINT');
  assert.deepEqual(stopped, ['SIGINT', 'SIGINT']);
  assert.equal(proc.exitCode, 130);
});
