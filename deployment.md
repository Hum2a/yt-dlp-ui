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
| `YTDLP_ANALYTICS_DB` | Optional SQLite path for first-party analytics |
| `PORT` | Port Render/Fly inject; defaults to `8000` |

### Notes

- The Docker image installs `yt-dlp` from PyPI; `YTDLP_ENGINE=auto` prefers the
  newer installed package over the in-repo fork copy.
- FFmpeg is installed via `apt` in the image, with `imageio-ffmpeg` as a local
  fallback.
- The download directory is the only writable location the API exposes to the
  browser.
