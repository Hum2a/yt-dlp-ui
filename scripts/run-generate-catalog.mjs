/**
 * Regenerate web/client/public/ytdlp-cli-catalog.json.
 *
 * Resolution order for the interpreter:
 *   1. PYTHON env var
 *   2. web/server/.venv (the server venv used by the web app)
 *   3. python3 / python / py on PATH
 */
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const script = path.join(root, 'devscripts', 'generate_ytdlp_cli_catalog.py');
const output = path.join(root, 'web', 'client', 'public', 'ytdlp-cli-catalog.json');

function candidates() {
  const list = [];
  if (process.env.PYTHON) list.push(process.env.PYTHON);
  const venv =
    process.platform === 'win32'
      ? path.join(root, 'web', 'server', '.venv', 'Scripts', 'python.exe')
      : path.join(root, 'web', 'server', '.venv', 'bin', 'python');
  if (fs.existsSync(venv)) list.push(venv);
  list.push('python3', 'python', 'py');
  return list;
}

let lastError = null;
for (const python of candidates()) {
  const r = spawnSync(python, [script], {
    cwd: root,
    stdio: 'inherit',
    env: { ...process.env, PYTHONPATH: root },
  });
  if (r.error) {
    lastError = r.error;
    continue;
  }
  process.exit(r.status ?? 0);
}

console.error('Could not find a Python interpreter. Set PYTHON or create web/server/.venv.');
if (lastError) console.error(lastError.message);
if (fs.existsSync(output)) {
  console.warn('Using the committed ytdlp-cli-catalog.json instead; the CLI reference may be slightly stale.');
  process.exit(0);
}
process.exit(1);
