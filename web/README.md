# Web UI (`web/`)

Browser UI and API that live alongside the upstream-style **`yt_dlp`** package in this repo.

| Directory | Stack | Notes |
|-----------|--------|--------|
| **`client/`** | Vite, React, TypeScript, Tailwind | Dev server proxies `/api` to the backend. |
| **`server/`** | FastAPI, uvicorn | Serves REST routes; runs `yt_dlp` for downloads and the sanitized CLI. |

## Documentation

- **Local setup, features overview, scripts:** [README.md § Web UI](../README.md#web-ui) (repository root).
- **Production (Render, env vars, FFmpeg, SPA routing):** [deployment.md](../deployment.md).
- **Env templates:** [`client/.env.example`](client/.env.example), [`server/.env.example`](server/.env.example).

## Commands (from repository root)

```bash
npm run install:web    # once: npm deps + web/server .venv
npm run dev            # client + server
```

Do not commit real `.env` files; they are gitignored under `client/` and `server/`.

## Tests (web server)

The FastAPI server has a pytest suite in `server/tests/`. It runs fully offline:
yt-dlp is replaced with a fake inside the tests, downloads go to a temporary
directory, and no licence key, cookies or network access are needed.

```bash
cd web/server
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1 — macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

`npm run install:web` already creates `web/server/.venv`; in that case just
install the dev extras into it and run pytest:

```bash
web/server/.venv/bin/pip install -e "web/server[dev]"
web/server/.venv/bin/pytest web/server/tests
```

The suite covers the option allowlist (`app/ydl_opts.py`), the job queue and
its HTTP routes (`app/jobs.py`, `app/download.py`), file listing/download/delete
and path-traversal rejection (`app/files.py`, `app/storage.py`), the sanitized
CLI terminal (`app/terminal.py`), metadata preview normalisation
(`app/preview.py`) and the health/auth helpers (`app/main.py`).

## Tests (web client)

The React client has a Vitest suite for its pure helpers in
`client/src/lib/*.test.ts` (`downloadOptions`, `format`, `youtube`). It needs no
browser, backend or network access:

```bash
npm --prefix web/client install   # once
npm --prefix web/client test
```

`npm run build` type-checks the test files too, because `tsc -b` includes `src`.

