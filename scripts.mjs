import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { EventEmitter } from 'node:events';

export function selectPython(env = process.env, exists = existsSync, platform = process.platform) {
  if (env.WELLNEXA_PYTHON) {
    return env.WELLNEXA_PYTHON;
  }
  const windowsPath = '.venv\\Scripts\\python.exe';
  const posixPath = '.venv/bin/python';
  if (platform === 'win32') {
    if (exists(windowsPath)) return windowsPath;
    if (exists(posixPath)) return posixPath;
  } else {
    if (exists(posixPath)) return posixPath;
    if (exists(windowsPath)) return windowsPath;
  }
  return 'python';
}

export function createLauncher(deps = {}) {
  const spawnFn = deps.spawn || spawn;
  const spawnSyncFn = deps.spawnSync || spawnSync;
  const proc = deps.process || process;
  const env = deps.env || proc.env || process.env;
  const exists = deps.exists || existsSync;
  const platform = deps.platform || proc.platform || process.platform;

  return function run(argv = proc.argv || process.argv) {
    const python = selectPython(env, exists, platform);
    const build = spawnSyncFn(proc.execPath || process.execPath, ['node_modules/vite/bin/vite.js', 'build', 'frontend'], { stdio: 'inherit' });
    if (!build || build.status !== 0) {
      proc.exit((build && build.status != null) ? build.status : 1);
      return;
    }
    const arg = (name) => argv.includes(name) ? argv[argv.indexOf(name) + 1] : undefined;
    const child = spawnFn(python, ['-m', 'uvicorn', 'backend.main:app', '--host', arg('--host') || env.HOST || '127.0.0.1',
      '--port', arg('--port') || env.PORT || '8000', '--no-access-log'], { stdio: 'inherit', env });

    let shuttingDown = false;
    const shutdown = (signal) => {
      if (shuttingDown) return;
      shuttingDown = true;
      try { child.kill(signal); } catch {}
    };
    for (const signal of ['SIGINT', 'SIGTERM']) {
      proc.on(signal, () => shutdown(signal));
    }
    child.on('error', () => {
      proc.exit(1);
    });
    child.on('exit', (code, signal) => {
      if (signal) {
        proc.exit(1);
        return;
      }
      proc.exit(code == null ? 1 : code);
    });
    return child;
  };
}

export const run = createLauncher();

const isMain = Boolean(process.argv[1]) && process.argv[1].endsWith('scripts.mjs');
if (isMain) {
  run();
}