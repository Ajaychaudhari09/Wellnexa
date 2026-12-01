import { test } from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { selectPython, createLauncher } from '../scripts.mjs';

test('explicit WELLNEXA_PYTHON wins', () => {
  const p = selectPython({ WELLNEXA_PYTHON: 'C:\\tools\\my python\\python.exe' }, () => false, 'win32');
  assert.equal(p, 'C:\\tools\\my python\\python.exe');
});

test('Windows venv path selected when present', () => {
  const p = selectPython({}, (x) => x === '.venv\\Scripts\\python.exe', 'win32');
  assert.equal(p, '.venv\\Scripts\\python.exe');
});

test('POSIX venv path selected when present', () => {
  const p = selectPython({}, (x) => x === '.venv/bin/python', 'linux');
  assert.equal(p, '.venv/bin/python');
});

test('falls back to python when no venv', () => {
  const p = selectPython({}, () => false, 'win32');
  assert.equal(p, 'python');
});

test('missing executable / spawn error exits nonzero', async () => {
  const proc = new EventEmitter();
  proc.argv = ['node', 'scripts.mjs'];
  proc.execPath = 'node';
  proc.env = {};
  proc.platform = 'win32';
  proc.exit = (code) => { proc.exitCode = code; };
  const child = new EventEmitter();
  child.kill = () => {};
  const spawn = () => { process.nextTick(() => child.emit('error', new Error('spawn ENOENT'))); return child; };
  const spawnSync = () => ({ status: 0 });
  const run = createLauncher({ spawn, spawnSync, process: proc, env: proc.env, platform: proc.platform, exists: () => false });
  run();
  await new Promise((r) => process.nextTick(r));
  assert.equal(proc.exitCode, 1);
});

test('failed build exits with build status', () => {
  const proc = new EventEmitter();
  proc.argv = ['node', 'scripts.mjs'];
  proc.execPath = 'node';
  proc.env = {};
  proc.platform = 'linux';
  proc.exit = (code) => { proc.exitCode = code; };
  const spawnSync = () => ({ status: 2 });
  const run = createLauncher({ spawn: () => {}, spawnSync, process: proc, env: proc.env, platform: proc.platform, exists: () => false });
  run();
  assert.equal(proc.exitCode, 2);
});

test('nonzero child exit propagates', async () => {
  const proc = new EventEmitter();
  proc.argv = ['node', 'scripts.mjs'];
  proc.execPath = 'node';
  proc.env = {};
  proc.platform = 'linux';
  proc.exit = (code) => { proc.exitCode = code; };
  const child = new EventEmitter();
  child.kill = () => {};
  const spawn = () => { process.nextTick(() => child.emit('exit', 7, null)); return child; };
  const spawnSync = () => ({ status: 0 });
  const run = createLauncher({ spawn, spawnSync, process: proc, env: proc.env, platform: proc.platform, exists: () => false });
  run();
  await new Promise((r) => process.nextTick(r));
  assert.equal(proc.exitCode, 7);
});

test('signal termination is not converted to success', async () => {
  const proc = new EventEmitter();
  proc.argv = ['node', 'scripts.mjs'];
  proc.execPath = 'node';
  proc.env = {};
  proc.platform = 'linux';
  proc.exit = (code) => { proc.exitCode = code; };
  const child = new EventEmitter();
  child.kill = () => {};
  const spawn = () => { process.nextTick(() => child.emit('exit', null, 'SIGTERM')); return child; };
  const spawnSync = () => ({ status: 0 });
  const run = createLauncher({ spawn, spawnSync, process: proc, env: proc.env, platform: proc.platform, exists: () => false });
  run();
  await new Promise((r) => process.nextTick(r));
  assert.equal(proc.exitCode, 1);
});