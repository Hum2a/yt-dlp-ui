# Security Policy

## Supported Versions

Only the latest commit on the default branch of `Hum2a/yt-dlp-ui` receives security updates.

## Security Model

`yt-dlp-ui` executes `yt-dlp` and manages downloaded files on the host machine. When deploying beyond `localhost`:

- Always configure **`YTDLP_AUTH`** (or a reverse-proxy authentication layer such as Cloudflare Access).
- Restrict **`YTDLP_CORS_ORIGINS`** to trusted frontend origins.
- Keep **`YTDLP_DOWNLOAD_DIR`** isolated from sensitive system directories.
- Rotate MCP Bearer tokens promptly if shared or exposed.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately through GitHub Security Advisories:
- Go to **Security → Advisories → Report a vulnerability** on this repository.

Please include:
- A clear description of the issue and its potential impact.
- Steps to reproduce or a proof-of-concept request.
- Your environment details (OS, Python version, Node version, deployment method).

We will acknowledge receipt and work on a fix as quickly as possible.
