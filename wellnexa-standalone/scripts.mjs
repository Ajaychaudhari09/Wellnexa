import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';

const python = process.env.WELLNEXA_PYTHON || (existsSync('.venv/bin/python') ? '.venv/bin/python' : 'python');
const build = spawnSync(process.execPath, ['node_modules/vite/bin/vite.js', 'build', 'frontend'], { stdio: 'inherit' });
if (build.status !== 0) process.exit(build.status || 1);
const arg = (name) => process.argv.includes(name) ? process.argv[process.argv.indexOf(name) + 1] : undefined;
const child = spawn(python, ['-m', 'uvicorn', 'backend.main:app', '--host', arg('--host') || process.env.HOST || '127.0.0.1',
  '--port', arg('--port') || process.env.PORT || '8000', '--no-access-log'], { stdio: 'inherit', env: process.env });
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => child.kill(signal));
child.on('exit', (code) => process.exit(code || 0));
