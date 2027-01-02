<div align="center">

<img src=".github/ui-banner.svg" alt="yt-dlp-ui banner" width="100%" />

<br />

[![Web Tests](https://github.com/Hum2a/yt-dlp-ui/actions/workflows/web-tests.yml/badge.svg)](https://github.com/Hum2a/yt-dlp-ui/actions/workflows/web-tests.yml)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=white)](https://react.dev/)
[![Vite 6](https://img.shields.io/badge/Vite-6-646CFF?style=flat-square&logo=vite&logoColor=white)](https://vite.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: Unlicense](https://img.shields.io/badge/License-Unlicense-blue?style=flat-square)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-a78bfa?style=flat-square)](CONTRIBUTING.md)

<p>
  <strong>A calm, local-first web cockpit for <a href="https://github.com/yt-dlp/yt-dlp">yt-dlp</a>.</strong><br />
  Paste a link, inspect metadata, pick playlist videos, monitor live jobs, copy local file paths, and keep every file on your machine.
</p>

[Features](#-features) ·
[Quick Start](#-quick-start) ·
[Architecture](#-architecture) ·
[Shortcuts](#-keyboard-shortcuts--qol) ·
[Testing](#-testing) ·
[Deployment](#-deployment) ·
[Security](#-security)

</div>

---

## ✨ Features

| Feature | What it does |
| --- | --- |
| **Download Cockpit** | Clean dark UI with Video / Audio / Custom modes, live engine & FFmpeg status, and persistent option presets. |
| **Automatic Playlist Detection** | Instantly detects YouTube `list=` links (video + playlist or pure playlist), SoundCloud sets, Bandcamp albums, and Vimeo showcases — no waiting for a preview round-trip. |
| **Interactive Playlist Picker** | Choose **Only this video**, **Select videos** (checkbox list with `Select all`, `Clear`, `Only pasted`, and a `Pasted` badge), or **Entire playlist**. |
| **Live Jobs Queue** | Real-time progress, speed, ETA, expandable `yt-dlp` logs, cancel, **Retry** on failed/cancelled jobs, **Copy URL**, and one-click **Copy path** for handing local files straight to scripts or AI agents. |
| **Local Library** | Search, filter (`Audio` / `Video` / `Other`), sort, download, bulk delete, **Copy dir**, and per-file **Copy path**. |
| **Sanitized CLI Terminal** | Run safe `yt-dlp` CLI commands directly from the browser without opening a shell. |
| **MCP Server Built In** | Optional `/api/mcp` endpoint protected by per-agent Bearer tokens so coding agents can inspect and download safely. |
| **Local-First & Safe** | Allowlisted `YoutubeDL` options, pinned output directory, path-traversal protection, optional HTTP Basic Auth, and zero third-party analytics. |

---

## 🚀 Quick Start

### Prerequisites
- **Node.js** 20+
- **Python** 3.10+
- **[FFmpeg](https://ffmpeg.org/)** on `PATH` (recommended for merging streams & audio extraction)

### Run locally

```bash
# 1. Install root + client dependencies and create web/server/.venv
npm run install:web

# 2. Start both the Vite dev server and FastAPI backend
npm run dev
```

| Service | Default URL |
| --- | --- |
| **Web UI (Vite)** | `http://localhost:5173` |
| **API (FastAPI)** | `http://127.0.0.1:8000` |
| **API Docs (Swagger)** | `http://127.0.0.1:8000/docs` |

> **Windows tip:** If the Vite dev server runs low on memory, run `npm run dev:client:fresh` to clear the Vite cache with tuned memory limits.

### Build & serve as a single process

```bash
npm run build:web   # Generates CLI catalog + builds web/client/dist
npm run start:web   # FastAPI serves both /api and the compiled SPA
```

---

## ⌨️ Keyboard Shortcuts & QoL

- **`Ctrl+Enter` / `Cmd+Enter`** inside the URL box starts the download immediately.
- **One-click Copy path** in both `/jobs` and `/library` copies the exact host OS path (e.g. `C:\...\video.mp4` or `/home/.../video.mp4`).
- **One-click Retry** on failed or cancelled jobs re-queues the exact URLs and options.
- **One-click Copy URL** in every job card header grabs the original link(s).
- **Safe playlist default**: pasting a `watch?v=...&list=...` URL defaults to **Only this video** so you never accidentally download a 200-video playlist.

---

## 🏗 Architecture

```mermaid
flowchart LR
    U[React + Vite UI] -->|/api/preview| API[FastAPI Server]
    U -->|/api/download| API
    U -->|/api/jobs| API
    U -->|/api/files| API
    A[MCP Client / Agent] -->|Bearer /api/mcp| API
    API --> OPT[Allowlisted ydl_opts]
    OPT --> YTDLP[yt-dlp Engine]
    YTDLP --> DIR[(Download Directory)]
```

Read the full breakdown in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

### Project Structure

```text
yt-dlp-ui/
├── web/
│   ├── client/          # React 19 + TypeScript + Tailwind v4 + Vite 6 SPA
│   │   └── src/
│   │       ├── api/     # Typed API client
│   │       ├── components/  # JobCard, PreviewResults, DownloadOptionsForm, UI primitives
│   │       ├── hooks/   # useJobs, useRuntime, useApiStatus
│   │       ├── lib/     # playlist, youtube, format, path, downloadOptions (+ tests)
│   │       └── pages/   # Home, Jobs, Library, Terminal, Formats, Audio, Subtitles, Network, Advanced, FAQ
│   └── server/          # FastAPI backend + pytest suite
│       ├── app/         # main, preview, download, jobs, ydl_opts, files, storage, terminal, mcp_server
│       └── tests/       # Offline unit & route tests
├── docs/                # Architecture & contributor documentation
├── scripts/             # Dev server, venv, catalog generation, and MCP token helpers
├── yt_dlp/              # Bundled yt-dlp engine
├── .github/             # Banner, workflows, Dependabot, security policy, issue & PR templates
└── deployment.md        # Production hosting guide (Render / Docker / auth / CORS)
```

---

## ⚙️ Environment Variables

Copy the example files when you want to customize defaults:

```bash
cp web/client/.env.example web/client/.env
cp web/server/.env.example web/server/.env
```

Common server variables:

| Variable | Purpose |
| --- | --- |
| `YTDLP_DOWNLOAD_DIR` | Directory where downloaded files and logs are stored. |
| `YTDLP_AUTH` | Optional HTTP Basic Auth in `user:pass` format (recommended on public hosts). |
| `YTDLP_CORS_ORIGINS` | Comma-separated extra origins allowed to call the API. |

Common client variables:

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE_URL` | API origin (no trailing slash) when client and server are deployed separately. |

---

## 🧪 Testing

Both suites run completely **offline** (no network, cookies, or downloads needed):

```bash
# Server tests (pytest)
pip install -e "web/server[dev]"
pytest web/server/tests -q

# Client tests (Vitest) & production build
npm --prefix web/client install
npm --prefix web/client test
npm run build:web
```

---

## 🚢 Deployment

See **[`deployment.md`](deployment.md)** for Docker, Render split-deploy (Static Site + Web Service), FFmpeg setup, CORS, and security hardening.

---

## 🔒 Security

Because this app runs `yt-dlp` on the host machine and can manage files on disk:
- Do **not** expose the API publicly without enabling `YTDLP_AUTH` or a reverse-proxy auth gate.
- All user options pass through a strict allowlist in `web/server/app/ydl_opts.py`.
- File operations strictly reject path traversal outside `YTDLP_DOWNLOAD_DIR`.

Please review [`.github/SECURITY.md`](.github/SECURITY.md) before reporting vulnerabilities.

---

## 🤝 Contributing

Contributions, bug reports, and feature ideas are welcome!
- Read [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`.github/CODE_OF_CONDUCT.md`](.github/CODE_OF_CONDUCT.md).
- Open an issue using the templates in [`.github/ISSUE_TEMPLATE/`](.github/ISSUE_TEMPLATE/).
- Make sure server tests, client tests, and the production build pass before opening a PR.

---

## 🙏 Credits & License

- Built on top of the incredible **[yt-dlp](https://github.com/yt-dlp/yt-dlp)** project. Full upstream CLI documentation is available at [github.com/yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp#readme) and [`supportedsites.md`](supportedsites.md).
- Released under the **[Unlicense](LICENSE)**.
