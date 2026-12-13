/**
 * Create web/server/.venv if missing and pip install -e web/server.
 *
 * Uses the first available Python launcher: $PYTHON, python, python3, or
 * `py -3` on Windows (the bare `python` command is not always on PATH).
 */
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const venvDir = path.join(root, 'web', 'server', '.venv');
const py =
  process.platform === 'win32'
    ? path.join(venvDir, 'Scripts', 'python.exe')
    : path.join(venvDir, 'bin', 'python');

function run(cmd, args, opts = {}) {
  const r = spawnSync(cmd, args, { stdio: 'inherit', ...opts });
  if (r.error) {
    console.error(r.error);
    process.exit(1);
  }
  if (r.status !== 0) {
    process.exit(r.status ?? 1);
  }
}

function findPython() {
  const candidates = [
    { cmd: process.env.PYTHON, args: [] },
    { cmd: 'python', args: [] },
    { cmd: 'python3', args: [] },
    { cmd: 'py', args: ['-3'] },
  ].filter((candidate) => candidate.cmd);

  for (const candidate of candidates) {
    const check = spawnSync(candidate.cmd, [...candidate.args, '-c', 'import sys; print(sys.version)'], {
      encoding: 'utf8',
    });
    if (check.status === 0) {
      return candidate;
    }
  }

  console.error('Could not find Python 3. Set PYTHON=/path/to/python3 or install it and retry.');
  process.exit(1);
}

if (!existsSync(py)) {
  const { cmd, args } = findPython();
  run(cmd, [...args, '-m', 'venv', venvDir], { cwd: root });
}

run(py, ['-m', 'pip', 'install', '-U', 'pip']);
run(py, ['-m', 'pip', 'install', '-e', path.join(root, 'web', 'server')]);
