# Architecture

`yt-dlp-ui` pairs a modern React/Vite SPA with a local FastAPI backend that wraps `yt-dlp` safely. Everything runs on your machine and writes directly to your configured download directory.

## High-Level Diagram

```mermaid
flowchart LR
    U[Browser / React SPA] -->|POST /api/preview| API[FastAPI Server]
    U -->|POST /api/download| API
    U -->|GET /api/jobs| API
    U -->|GET /api/files| API
    U -->|POST /api/terminal/run| API

    A[AI Agents / MCP Clients] -->|Bearer Token /api/mcp| MCP[MCP Server]
    MCP --> JQ

    API --> PREV[Metadata Preview]
    API --> JQ[Job Queue & Worker]
    API --> FS[Safe File Store]
    API --> TERM[Sanitized CLI Runner]

    JQ --> OPT[Allowlisted ydl_opts]
    OPT --> YTDLP[yt-dlp Engine]
    PREV --> YTDLP
    TERM --> YTDLP
    YTDLP --> DIR[(YTDLP_DOWNLOAD_DIR)]
    FS --> DIR
```

## Components

### Web Client (`web/client/`)
- **Cockpit (`HomePage.tsx`)** — URL input with `Ctrl+Enter` download shortcut, instant playlist detection (`lib/playlist.ts`), preview trigger, and Download options form.
- **Preview (`PreviewResults.tsx`)** — Video format/subtitle summary and interactive playlist checklist (`Select all`, `Clear`, `Only pasted`, and `Pasted` badge).
- **Jobs (`JobsPage.tsx`, `JobCard.tsx`)** — Live polling queue with progress bars, speed/ETA, raw logs, **Retry**, **Copy URL**, and one-click **Copy path** for local agent handoffs.
- **Library (`LibraryPage.tsx`)** — Search, filter, sort, download, bulk delete, **Copy dir**, and per-file **Copy path**.
- **Terminal (`TerminalPage.tsx`)** — Runs a sanitized allowlist of `yt-dlp` CLI flags from the browser.
- **Settings Pages** — Dedicated views for Formats, Audio, Subtitles, Network, Advanced JSON options, and a generated CLI FAQ catalog.

### Web Server (`web/server/app/`)
- **`main.py`** — FastAPI app, CORS, security headers, optional HTTP Basic Auth (`YTDLP_AUTH`), MCP ASGI mount, and built SPA static hosting.
- **`preview.py`** — Calls `yt_dlp` with `extract_flat='in_playlist'` and `skip_download=True` to return normalized video/playlist metadata without downloading.
- **`ydl_opts.py`** — Strict allowlist converting client options into safe `YoutubeDL` kwargs. Output paths and templates are always pinned to `YTDLP_DOWNLOAD_DIR`.
- **`jobs.py` / `download.py`** — Background worker queue with progress hooks, cancellation, persistent job metadata, and log streaming.
- **`files.py` / `storage.py`** — Lists, streams, signs, and deletes files inside `YTDLP_DOWNLOAD_DIR` with strict path-traversal rejection.
- **`terminal.py`** — Validates and executes safe `yt-dlp` CLI invocations without spawning a shell.
- **`mcp_server.py` / `mcp_auth.py`** — Per-agent Bearer-token authenticated MCP endpoint (`/api/mcp`).

### Shared Path Utility
- `web/client/src/lib/path.ts` joins the server's `download_dir` with each file's `relpath` using the host OS separator (`\` on Windows, `/` on POSIX), so copied paths work immediately in local shells and coding agents.
