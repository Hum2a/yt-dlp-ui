# Deploying yt-dlp studio

The web UI is a Vite/React SPA plus a FastAPI service that runs `yt-dlp` and
FFmpeg. There are two practical shapes:

| Shape | Frontend | API | Best for |
|-------|----------|-----|----------|
| **One service (recommended)** | Served by FastAPI from `web/client/dist` | Same process | `downloader.humza.website` behind Cloudflare |
| **Split** | Cloudflare Pages | Render / Fly / VPS | Independent scaling, CDN edge |

Cloudflare Pages can host the static UI but **cannot run Python or yt-dlp**, so
the downloader itself needs a container host, a VPS, or a tunnel to an
always-on machine.

---

## 1. One service (Docker + Render + Cloudflare DNS)

The repo ships a multi-stage `Dockerfile` (Node builds the SPA, Python runs the
API with system FFmpeg) and a `render.yaml` blueprint.

### Deploy on Render

1. Push this repository to GitHub.
2. Render Dashboard → **New → Blueprint** → select the repo. Render reads
   `render.yaml` and creates `ytdlp-studio`.
3. The blueprint mounts a 10 GB disk at `/data` and sets
   `YTDLP_DOWNLOAD_DIR=/data/downloads`. Attached disks require a paid instance
   (`starter`), not the free tier.
4. Wait for the health check at `/api/health` to pass. Note the service host,
   e.g. `ytdlp-studio.onrender.com`.

Manual alternative without the blueprint:

| Setting | Value |
|---------|-------|
| Runtime | Docker |
| Dockerfile | `./Dockerfile` |
| Health check | `/api/health` |
| Disk | mount `/data`, 10 GB |
| `YTDLP_DOWNLOAD_DIR` | `/data/downloads` |
| `YTDLP_CORS_ORIGINS` | `https://downloader.humza.website` |

### Point the Cloudflare subdomain at it

In the Cloudflare dashboard for `humza.website` → **DNS → Records**:

| Type | Name | Target | Proxy |
|------|------|--------|-------|
| CNAME | `downloader` | `ytdlp-studio.onrender.com` | Proxied (orange cloud) |

Then **SSL/TLS → Overview** → encryption mode **Full (strict)**. Render serves a
valid certificate for its own hostname, so strict mode works through the proxy.

Cloudflare proxy timeouts are fine here: downloads are queued in a background
worker and the browser only polls `/api/jobs`, so no long-lived HTTP request is
kept open.

Optional hardening:

- **WAF → Rate limiting** on `/api/download`, `/api/terminal/run` and
  `/api/preview` (e.g. 30 requests/minute per IP).
- **Access** (Zero Trust) for a private instance, or leave the app public.
- The API only downloads to its own disk; files are served from
  `/api/files/download` with path-traversal protection.

### CLI deploy with Docker

```bash
docker build -t ytdlp-studio .
docker run -d --name ytdlp-studio -p 8000:8000 \
  -e YTDLP_CORS_ORIGINS=https://downloader.humza.website \
  -v ytdlp-downloads:/data/downloads \
  ytdlp-studio
```

Any VPS with Docker works the same way: expose port 8000, put Cloudflare in
front of it (proxied DNS record or `cloudflared tunnel`).

---

## 2. Split deployment (Cloudflare Pages + separate API)

Useful when you want the SPA on Cloudflare's edge and the API elsewhere.

### API (Render / Fly / VPS)

- Build: `pip install ./web/server` (pulls a current `yt-dlp` and
  `imageio-ffmpeg`).
- Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --app-dir web/server`.
- Serve the SPA from the API too if you like; the split setup simply ignores it.
- Install system FFmpeg for merging and audio extraction, or rely on the
  bundled `imageio-ffmpeg` binary the server detects automatically.

Set `YTDLP_CORS_ORIGINS` to the Pages origin, e.g.
`https://downloader.humza.website`.

### Frontend (Cloudflare Pages)

| Setting | Value |
|---------|-------|
| Root directory | `web/client` |
| Build command | `npm ci && npm run build` |
| Output directory | `dist` |
| `VITE_API_BASE_URL` | `https://ytdlp-studio.onrender.com` (no trailing slash) |

`web/client/public/_redirects` already contains the SPA fallback:

```
/*  /index.html  200
```

`VITE_*` variables are baked in at build time, so rebuild after changing the API
URL.

### CLI deploy with Wrangler

```bash
cd web/client
npm ci
VITE_API_BASE_URL=https://ytdlp-studio.onrender.com npm run build
npx wrangler pages deploy dist --project-name ytdlp-studio
```

Wrangler needs `CLOUDFLARE_API_TOKEN` (Pages: Edit) and
`CLOUDFLARE_ACCOUNT_ID`, or an interactive `npx wrangler login`.

---

## 3. Cloudflare Tunnel to your own machine (current setup)

This is what `downloader.humza.website` runs on today: the API is local, and a
Cloudflare Tunnel publishes it. Files stay on the PC's disk.

| Piece | Value |
|-------|-------|
| Tunnel | `ytdlp-studio` (`aa38cc9f-9e77-48fe-985f-71652fdfd991`) |
| Public hostname | `downloader.humza.website` (proxied CNAME, created by `cloudflared`) |
| Origin | `http://127.0.0.1:8010` |
| Tunnel config | `%USERPROFILE%\.cloudflared\config.yml` |
| Binary | `%USERPROFILE%\Tools\cloudflared\cloudflared.exe` |
| Logs | `%LOCALAPPDATA%\ytdlp-studio\logs` |

### Start / stop

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-public.ps1
powershell -ExecutionPolicy Bypass -File scripts\stop-public.ps1
```

`start-public.ps1` starts uvicorn on `127.0.0.1:8010` if it is not already
listening, then runs the tunnel, both hidden. It is registered as the logon
scheduled task **yt-dlp studio**, so the site comes back after a reboot.

### Recreating the tunnel from scratch

```powershell
cloudflared tunnel login                                   # pick the humza.website zone
cloudflared tunnel create ytdlp-studio
cloudflared tunnel route dns ytdlp-studio downloader.humza.website
cloudflared tunnel run ytdlp-studio
```

`config.yml` needs the ingress rule:

```yaml
tunnel: aa38cc9f-9e77-48fe-985f-71652fdfd991
credentials-file: C:\Users\Humza\.cloudflared\aa38cc9f-9e77-48fe-985f-71652fdfd991.json

ingress:
  - hostname: downloader.humza.website
    service: http://127.0.0.1:8010
  - service: http_status:404
```

### Login required

Because this server can write and delete files and run yt-dlp on the host, the
API is behind HTTP Basic auth. Credentials live in `web/server/.env` (ignored by
git):

```
YTDLP_AUTH=studio:<password>
```

`/healthz` stays open for probes and Cloudflare health checks. Because the
password is inside the cloudflared handshake, Cloudflare's edge sees the
`Authorization` header — use **Always Use HTTPS** and keep the tunnel
certificate in `%USERPROFILE%\.cloudflared\`.

Rotate the password by editing `web/server/.env` and restarting the server.

The machine must stay on; a tunnel gives no uptime guarantee. If it sleeps or
loses network, Cloudflare returns error 1033.

---

## 4. Remote MCP Server (`/api/mcp`)

AI agents can connect to yt-dlp Studio remotely over Streamable HTTP MCP at:

```
https://downloader.humza.website/api/mcp
```

MCP authentication is separate from the web UI's HTTP Basic auth. Each agent gets
its own Bearer token; only SHA-256 hashes are stored in `YTDLP_MCP_KEYS_JSON` in
`web/server/.env`.

### Client connector config

Set `YTDLP_MCP_TOKEN` in your agent's environment, then add:

```json
{
  "mcpServers": {
    "ytdlp-studio": {
      "url": "https://downloader.humza.website/api/mcp",
      "headers": {
        "Authorization": "Bearer ${env:YTDLP_MCP_TOKEN}"
      }
    }
  }
}
```

### Creating, rotating, listing, and revoking agent tokens

Run from the repository root (prints the token once, updates only the stored
hash in `web/server/.env`, and leaves all other settings untouched):

```powershell
# Create or rotate a token with read + download scopes
web\server\.venv\Scripts\python.exe scripts\manage-mcp-token.py --agent claude

# Create a read-only token
web\server\.venv\Scripts\python.exe scripts\manage-mcp-token.py --agent observer --scopes read

# Opt in to the read-only yt-dlp query CLI tool ("cli" scope)
web\server\.venv\Scripts\python.exe scripts\manage-mcp-token.py --agent power-agent --scopes read,download,cli

# List configured agents and scopes (never prints tokens or hashes)
web\server\.venv\Scripts\python.exe scripts\manage-mcp-token.py --list

# Revoke an agent token
web\server\.venv\Scripts\python.exe scripts\manage-mcp-token.py --agent observer --revoke
```

Restart the server (`scripts\stop-public.ps1` then `scripts\start-public.ps1`)
after creating, rotating, or revoking a token. The script also generates
`YTDLP_SIGNING_SECRET` on first run if missing so signed download links keep
working across restarts.

### Protocol behaviour

- `POST /api/mcp`: JSON-RPC requests (`initialize`, `tools/list`, `tools/call`,
  `ping`, etc.) returning `application/json`.
- `POST /api/mcp` with notifications (e.g. `notifications/initialized`): returns
  `202 Accepted`.
- `GET /api/mcp` and `DELETE /api/mcp`: returns `405 Method Not Allowed` with
  `Allow: POST` (never the SPA HTML).
- Missing/invalid Bearer token (including HTTP Basic credentials): returns
  `401 Unauthorized` with `WWW-Authenticate: Bearer`.

### Available tools and scopes

| Tool | Scope | Purpose |
|------|-------|---------|
| `get_video_info(url)` | `read` | Rich metadata (title, channel, description, duration, views, likes, upload_date, formats, subtitles, automatic_captions, thumbnails) without downloading |
| `get_subtitles(url, lang="en", auto=True, max_chars=20000)` | `read` | Fetch subtitles or auto-captions as plain text without downloading media |
| `search(query, limit=5)` | `read` | YouTube search via yt-dlp `ytsearch` |
| `list_jobs(limit=20)` | `read` | Recent download jobs (persisted across restarts in `.logs/jobs.json`) |
| `get_job(job_id)` | `read` | Status, progress, logs, and produced `file_id`s |
| `list_files(limit=50)` | `read` | Downloaded files with `file_id` |
| `get_file_link(file_id, expires_in_seconds=3600)` | `read` | Short-lived signed HTTPS download URL (60s–3600s) under `downloader.humza.website` |
| `get_runtime()` | `read` | yt-dlp engine version, FFmpeg availability, Python, and platform |
| `get_storage_status()` | `read` | Disk usage, cap, active jobs, retention policy, and safety limits |
| `get_audit_log(limit=50)` | `read` | Recent MCP audit log entries (never secrets) |
| `download(url, kind, quality, format, start, end, urls, allow_playlist, playlist_items, options)` | `download` | Queue single, batch (up to 16), or playlist jobs with full allowlisted options (`format_custom`, subtitles, SponsorBlock, thumbnails, metadata, proxy, retries, `extra_options`, all audio/video codecs) |
| `cancel_job(job_id)` | `download` | Cancel a queued or running download job |
| `delete_job(job_id)` | `download` | Remove a finished job from history |
| `delete_file(file_id)` | `download` | Delete a file by `file_id` |
| `ytdlp_query(args)` | `cli` | Sanitized read-only yt-dlp inspection flags (no shell, no file writes, forces `--simulate --skip-download --no-cache-dir`) |

**MCP Resources** (all require `read` scope): `ytdlp://runtime`, `ytdlp://storage`, `ytdlp://jobs`, `ytdlp://files`.

**MCP Prompts**: `summarize_video`, `download_clip`, `extract_audio`.

No shell execution or arbitrary file-write flags are exposed over MCP.

### Safety limits & audit log

All limits are configurable in `web/server/.env`:

| Variable | Default | Purpose |
|----------|---------|---------|
| `YTDLP_MCP_RATE_LIMIT_PER_MIN` | `60` | Per-agent HTTP requests per minute to `/api/mcp` |
| `YTDLP_MCP_DOWNLOAD_RATE_LIMIT_PER_MIN` | `10` | Per-agent `download` calls per minute |
| `YTDLP_MCP_MAX_FILESIZE_MB` | `500` | Max download size enforced via yt-dlp |
| `YTDLP_MCP_MAX_DURATION_SEC` | `3600` | Max media (or trimmed clip) duration in seconds |
| `YTDLP_MCP_MAX_QUEUED_JOBS` | `5` | Max concurrent queued/running jobs |
| `YTDLP_MCP_MAX_PLAYLIST_ITEMS` | `20` | Max playlist entries selectable in one MCP download |
| `YTDLP_MCP_MAX_DISK_MB` | `10240` | Disk usage cap for new MCP downloads |
| `YTDLP_MCP_RETENTION_DAYS` | `7` | Auto-delete downloaded files older than N days |
| `YTDLP_MCP_AUDIT_LOG` | `<downloads>/.logs/mcp-audit.jsonl` | Append-only JSONL audit log of agent downloads/deletes |
| `YTDLP_SIGNING_SECRET` | *(auto-generated)* | HMAC key for signed download links |
| `YTDLP_PUBLIC_BASE_URL` | `https://downloader.humza.website` | Origin used in signed download links |

---

## Local development

```bash
npm run install:web      # client deps + server venv + server deps
npm run dev              # Vite on :5173, API on :8000
npm run build:web        # type-check + production SPA
npm run start:web        # API + built SPA on :8000
```

Environment templates:

| Copy | To |
|------|-----|
| `web/client/.env.example` | `web/client/.env` |
| `web/server/.env.example` | `web/server/.env` |

### Server environment variables

| Variable | Purpose |
|----------|---------|
| `YTDLP_DOWNLOAD_DIR` | Absolute download directory (default `web/server/data/downloads`) |
| `YTDLP_CORS_ORIGINS` | Comma-separated allowed browser origins |
| `YTDLP_ENGINE` | `auto` (default), `installed`, or `bundled` |
| `YTDLP_AUTH` | `user:password` to require HTTP Basic auth (also `YTDLP_AUTH_USER` / `YTDLP_AUTH_PASS`) |
| `YTDLP_MCP_KEYS_JSON` | JSON array of `{agent, hash, scopes}` for `/api/mcp` Bearer auth |
| `YTDLP_SIGNING_SECRET` | HMAC secret for short-lived signed download URLs |
| `YTDLP_PUBLIC_BASE_URL` | Public origin for signed download URLs (default `https://downloader.humza.website`) |
| `YTDLP_ANALYTICS_DB` | Optional SQLite path for first-party analytics |
| `PORT` | Port Render/Fly inject; defaults to `8000` |

### Notes

- The Docker image installs `yt-dlp` from PyPI; `YTDLP_ENGINE=auto` prefers the
  newer installed package over the in-repo fork copy.
- FFmpeg is installed via `apt` in the image, with `imageio-ffmpeg` as a local
  fallback.
- The download directory is the only writable location the API exposes to the
  browser.
