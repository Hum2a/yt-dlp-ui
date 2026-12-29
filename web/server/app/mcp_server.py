"""Streamable HTTP MCP server mounted at ``/api/mcp`` on the FastAPI app.

Security model:
- Separate per-agent Bearer token authentication (``YTDLP_MCP_KEYS_JSON`` stores
  only SHA-256 hashes, never plaintext tokens). HTTP Basic auth is rejected.
- Scope enforcement per tool: ``read`` vs ``download``.
- Per-agent sliding-window rate limits (general requests and download starts).
- Hard caps on file size, duration, concurrent/queued jobs, and disk usage
  with automatic deletion of files older than ``YTDLP_MCP_RETENTION_DAYS`` (7d).
- Append-only JSONL audit log for downloads and deletions (no secrets logged).
- No shell, terminal, or arbitrary yt-dlp flag execution exposed.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
from typing import Any, Literal
from urllib.parse import urlparse

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import Receive, Scope, Send

from app import audit, files, jobs, preview, storage
from app.engine import ffmpeg_info
from app.mcp_auth import (
    AgentIdentity,
    authenticate_bearer,
    current_agent,
    download_limiter,
    request_limiter,
)
from app.terminal import _URL_RE

logger = logging.getLogger(__name__)


def _env_int(name: str, default: int, *, minimum: int = 1) -> int:
    raw = (os.environ.get(name) or '').strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, value)


def _env_float(name: str, default: float, *, minimum: float = 0.0) -> float:
    raw = (os.environ.get(name) or '').strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(minimum, value)


def mcp_limits() -> dict[str, Any]:
    return {
        'rate_limit_per_min': _env_int('YTDLP_MCP_RATE_LIMIT_PER_MIN', 60),
        'download_rate_limit_per_min': _env_int('YTDLP_MCP_DOWNLOAD_RATE_LIMIT_PER_MIN', 10),
        'max_filesize_mb': _env_int('YTDLP_MCP_MAX_FILESIZE_MB', 500),
        'max_duration_sec': _env_int('YTDLP_MCP_MAX_DURATION_SEC', 3600),
        'max_queued_jobs': _env_int('YTDLP_MCP_MAX_QUEUED_JOBS', 5),
        'max_disk_mb': _env_int('YTDLP_MCP_MAX_DISK_MB', 10240),
        'retention_days': _env_float('YTDLP_MCP_RETENTION_DAYS', 7.0),
    }


def _parse_timestamp(value: str | float | int | None, field_name: str) -> float | None:
    if value is None or value == '':
        return None
    if isinstance(value, (int, float)):
        secs = float(value)
        if secs < 0:
            raise ValueError(f'{field_name} must be non-negative.')
        return secs
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r'\d+(?:\.\d+)?', text):
        return float(text)
    parts = text.split(':')
    if len(parts) not in (2, 3):
        raise ValueError(f'Invalid {field_name} timestamp: {text!r}. Use seconds or HH:MM:SS.')
    try:
        nums = [float(p) for p in parts]
    except ValueError as exc:
        raise ValueError(f'Invalid {field_name} timestamp: {text!r}.') from exc
    if any(n < 0 for n in nums):
        raise ValueError(f'{field_name} must be non-negative.')
    if len(nums) == 2:
        return nums[0] * 60.0 + nums[1]
    return nums[0] * 3600.0 + nums[1] * 60.0 + nums[2]


def _require_scope(scope: str) -> AgentIdentity:
    from mcp.server.mcpserver.exceptions import ToolError

    identity = current_agent.get()
    if identity is None:
        raise ToolError('Authentication required.')
    if not identity.has_scope(scope):
        raise ToolError(f'Insufficient scope: requires "{scope}".')
    return identity


def _validate_url(url: str) -> str:
    from mcp.server.mcpserver.exceptions import ToolError

    cleaned = (url or '').strip()
    if not cleaned or not _URL_RE.match(cleaned):
        raise ToolError('Only http:// or https:// URLs are allowed.')
    return cleaned


def _video_info_payload(raw: dict[str, Any]) -> dict[str, Any]:
    if not raw.get('ok'):
        return raw
    base: dict[str, Any] = {
        'ok': True,
        'kind': raw.get('kind'),
        'id': raw.get('id'),
        'url': raw.get('url'),
        'webpage_url': raw.get('webpage_url'),
        'title': raw.get('title'),
        'channel': raw.get('uploader'),
        'duration': raw.get('duration'),
        'thumbnail': raw.get('thumbnail'),
        'live_status': raw.get('live_status'),
    }
    if raw.get('kind') == 'playlist':
        base['item_count'] = raw.get('item_count')
        base['entries'] = raw.get('entries', [])[:25]
    else:
        base['format_count'] = raw.get('format_count', 0)
        base['formats'] = raw.get('formats', [])[:30]
    return base


def _build_download_options(
    *,
    kind: str,
    quality: str | None,
    fmt: str | None,
    start_sec: float | None,
    end_sec: float | None,
    max_filesize_bytes: int,
) -> dict[str, Any]:
    from mcp.server.mcpserver.exceptions import ToolError

    has_ffmpeg = bool(ffmpeg_info()['available'])
    opts: dict[str, Any] = {
        'noplaylist': True,
        'extra_options': {'max_filesize': max_filesize_bytes},
    }
    if start_sec is not None or end_sec is not None:
        if not has_ffmpeg:
            raise ToolError('Trimming requires FFmpeg on the server.')
        if start_sec is not None:
            opts['section_start'] = start_sec
        if end_sec is not None:
            opts['section_end'] = end_sec

    q = (quality or '').strip().lower()
    f = (fmt or '').strip().lower()

    if kind == 'audio':
        if f and f not in ('mp3', 'm4a'):
            raise ToolError('For audio downloads, format must be "mp3" or "m4a".')
        audio_codec = f or 'mp3'
        if not has_ffmpeg:
            raise ToolError('Audio extraction requires FFmpeg on the server.')
        bitrate = '192'
        if q:
            m = re.match(r'^(\d{2,3})', q)
            if m:
                bitrate = str(max(64, min(320, int(m.group(1)))))
        opts['format_preset'] = 'audio'
        opts['extract_audio'] = True
        opts['audio_codec'] = audio_codec
        opts['audio_quality'] = bitrate
    else:
        if f and f not in ('mp4',):
            raise ToolError('For video downloads, format must be "mp4".')
        if q in ('', 'best'):
            preset = 'best'
        elif q in ('1080', '1080p', 'best_1080'):
            preset = 'best_1080'
        elif q in ('720', '720p', 'best_720'):
            preset = 'best_720'
        elif q in ('480', '480p', 'best_480'):
            preset = 'best_480'
        else:
            preset = 'best'
        opts['format_preset'] = preset
        opts['merge_output_format'] = 'mp4'
    return opts


def _job_summary(snapshot: dict[str, Any]) -> dict[str, Any]:
    file_entries = []
    for item in snapshot.get('files') or []:
        rel = str(item.get('relpath') or '')
        fid = item.get('file_id') or (storage.file_id_for_relpath(rel) if rel else None)
        file_entries.append(
            {
                'file_id': fid,
                'name': item.get('name'),
                'size': item.get('size'),
                'ext': item.get('ext'),
                'kind': item.get('kind'),
            }
        )
    out = dict(snapshot)
    out['job_id'] = snapshot.get('id')
    out['files'] = file_entries
    return out


def _search_youtube(query: str, limit: int) -> list[dict[str, Any]]:
    import yt_dlp

    opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'noprogress': True,
        'extract_flat': True,
        'socket_timeout': 25,
        'cachedir': False,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f'ytsearch{limit}:{query}', download=False)
    entries = (info or {}).get('entries') or []
    results: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        vid = entry.get('id')
        url = entry.get('url') or entry.get('webpage_url')
        if url and not str(url).startswith(('http://', 'https://')) and vid:
            url = f'https://www.youtube.com/watch?v={vid}'
        thumbs = entry.get('thumbnails') or []
        thumb = entry.get('thumbnail') or (thumbs[-1].get('url') if thumbs and isinstance(thumbs[-1], dict) else None)
        results.append(
            {
                'id': vid,
                'title': entry.get('title'),
                'url': url,
                'channel': entry.get('channel') or entry.get('uploader'),
                'duration': entry.get('duration'),
                'view_count': entry.get('view_count'),
                'thumbnail': thumb,
            }
        )
    return results


def build_mcp_server():
    """Create the ``MCPServer`` instance with all yt-dlp Studio tools registered."""
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    mcp = MCPServer(
        name='ytdlp-studio',
        title='yt-dlp Studio',
        description='Remote media info, search, download queue, and file management via yt-dlp.',
        instructions=(
            'Use get_video_info or search to inspect videos before downloading. '
            'download queues a background job and returns job_id; poll get_job until '
            'completed, then call get_file_link(file_id) for a short-lived HTTPS download URL.'
        ),
        version='0.2.0',
    )

    @mcp.tool(
        name='get_video_info',
        description='Fetch title, channel, duration, formats, and thumbnail for a URL without downloading.',
    )
    def get_video_info(url: str) -> dict[str, Any]:
        _require_scope('read')
        cleaned = _validate_url(url)
        raw = preview.extract_preview(cleaned)
        if not raw.get('ok'):
            raise ToolError(str(raw.get('error') or 'Could not fetch video info.'))
        return _video_info_payload(raw)

    @mcp.tool(
        name='download',
        description=(
            'Queue a video or audio download job and return job_id. '
            'Supports optional quality (e.g. best, 1080p, 720p, 480p or audio bitrate), '
            'format (mp4, mp3, m4a), and optional start/end trim timestamps.'
        ),
    )
    def download(
        url: str,
        kind: Literal['video', 'audio'] = 'video',
        quality: str | None = None,
        format: Literal['mp4', 'mp3', 'm4a'] | None = None,
        start: str | float | None = None,
        end: str | float | None = None,
    ) -> dict[str, Any]:
        identity = _require_scope('download')
        cleaned = _validate_url(url)
        limits = mcp_limits()

        allowed, retry_after = download_limiter.check(
            identity.agent, limits['download_rate_limit_per_min']
        )
        if not allowed:
            raise ToolError(
                f'Download rate limit exceeded. Try again in {retry_after}s.'
            )

        try:
            start_sec = _parse_timestamp(start, 'start')
            end_sec = _parse_timestamp(end, 'end')
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        if start_sec is not None and end_sec is not None and end_sec <= start_sec:
            raise ToolError('end must be greater than start.')

        if jobs.active_job_count() >= limits['max_queued_jobs']:
            raise ToolError(
                f'Queue is full (max {limits["max_queued_jobs"]} active/queued jobs). '
                'Wait for existing jobs to finish.'
            )

        deleted_old = storage.cleanup_expired_files(limits['retention_days'])
        if deleted_old:
            audit.log_event(
                'retention_cleanup',
                agent='system',
                deleted_count=len(deleted_old),
                retention_days=limits['retention_days'],
            )
        disk_cap_bytes = limits['max_disk_mb'] * 1024 * 1024
        if storage.total_disk_usage() >= disk_cap_bytes:
            raise ToolError(
                f'Disk usage cap reached ({limits["max_disk_mb"]} MB). '
                'Delete old files before queuing more downloads.'
            )

        meta = preview.extract_preview(cleaned)
        if not meta.get('ok'):
            raise ToolError(str(meta.get('error') or 'Could not inspect media URL.'))
        if meta.get('kind') == 'playlist':
            raise ToolError('Playlists are not supported via MCP download; pass a single video URL.')
        if meta.get('live_status') == 'is_live':
            raise ToolError('Live streams cannot be downloaded via MCP.')

        duration = meta.get('duration')
        max_dur = limits['max_duration_sec']
        if isinstance(duration, (int, float)) and duration > 0:
            if start_sec is not None or end_sec is not None:
                eff_start = start_sec or 0.0
                eff_end = min(float(duration), end_sec) if end_sec is not None else float(duration)
                effective_duration = max(0.0, eff_end - eff_start)
            else:
                effective_duration = float(duration)
            if effective_duration > max_dur:
                raise ToolError(
                    f'Duration ({int(effective_duration)}s) exceeds max allowed ({max_dur}s).'
                )

        max_filesize_bytes = limits['max_filesize_mb'] * 1024 * 1024
        opts = _build_download_options(
            kind=kind,
            quality=quality,
            fmt=format,
            start_sec=start_sec,
            end_sec=end_sec,
            max_filesize_bytes=max_filesize_bytes,
        )

        def _on_finished(job: jobs.Job) -> None:
            snap = job.snapshot(detail=False)
            audit.log_event(
                'download_finished',
                agent=identity.agent,
                job_id=job.id,
                url=cleaned,
                status=snap.get('status'),
                error=snap.get('error'),
                files=[item.get('name') for item in snap.get('files') or []],
            )

        job = jobs.start_job([cleaned], opts, agent=identity.agent, on_finished=_on_finished)
        audit.log_event(
            'download_queued',
            agent=identity.agent,
            job_id=job.id,
            url=cleaned,
            title=meta.get('title'),
            kind=kind,
            quality=quality,
            format=format or ('mp3' if kind == 'audio' else 'mp4'),
            start=start,
            end=end,
        )
        return {
            'ok': True,
            'job_id': job.id,
            'status': job.status,
            'url': cleaned,
            'title': meta.get('title'),
            'kind': kind,
            'quality': quality,
            'format': format or ('mp3' if kind == 'audio' else 'mp4'),
            'start': start_sec,
            'end': end_sec,
            'message': 'Download queued. Poll get_job(job_id) for progress and file_id.',
        }

    @mcp.tool(
        name='get_job',
        description='Get status, progress, logs, and produced file_ids for a download job.',
    )
    def get_job(job_id: str) -> dict[str, Any]:
        _require_scope('read')
        job = jobs.get_job((job_id or '').strip())
        if job is None:
            raise ToolError(f'Job not found: {job_id}')
        return {'ok': True, 'job': _job_summary(job.snapshot(detail=True))}

    @mcp.tool(
        name='list_jobs',
        description='List recent download jobs (newest first).',
    )
    def list_jobs(limit: int = 20) -> dict[str, Any]:
        _require_scope('read')
        n = max(1, min(100, int(limit)))
        items = [_job_summary(item) for item in jobs.list_jobs()[:n]]
        return {'ok': True, 'count': len(items), 'jobs': items}

    @mcp.tool(
        name='list_files',
        description='List downloaded files available in the library, newest first.',
    )
    def list_files(limit: int = 50) -> dict[str, Any]:
        _require_scope('read')
        limits = mcp_limits()
        storage.cleanup_expired_files(limits['retention_days'])
        n = max(1, min(200, int(limit)))
        all_files = storage.list_files()
        return {
            'ok': True,
            'count': min(n, len(all_files)),
            'total_count': len(all_files),
            'total_size': sum(int(item['size']) for item in all_files),
            'files': all_files[:n],
        }

    @mcp.tool(
        name='get_file_link',
        description='Create a short-lived signed HTTPS download URL (default 1 hour) for a file_id.',
    )
    def get_file_link(file_id: str, expires_in_seconds: int = 3600) -> dict[str, Any]:
        _require_scope('read')
        resolved = storage.resolve_file_id(file_id)
        if resolved is None:
            raise ToolError(f'File not found: {file_id}')
        info, _ = resolved
        signed = files.build_signed_file_url(str(info['file_id']), expires_in_seconds)
        return {
            'ok': True,
            'file_id': info['file_id'],
            'name': info['name'],
            'size': info['size'],
            'ext': info['ext'],
            **signed,
        }

    @mcp.tool(
        name='delete_file',
        description='Delete a downloaded file by file_id. Requires the "download" scope.',
    )
    def delete_file(file_id: str) -> dict[str, Any]:
        identity = _require_scope('download')
        resolved = storage.resolve_file_id(file_id)
        if resolved is None:
            raise ToolError(f'File not found: {file_id}')
        info, target = resolved
        try:
            target.unlink()
        except OSError as exc:
            raise ToolError(f'Could not delete file: {exc}') from exc
        audit.log_event(
            'file_deleted',
            agent=identity.agent,
            file_id=info['file_id'],
            filename=info['name'],
        )
        return {'ok': True, 'deleted': info['name'], 'file_id': info['file_id']}

    @mcp.tool(
        name='search',
        description='Search YouTube via yt-dlp ytsearch and return metadata results without downloading.',
    )
    def search(query: str, limit: int = 5) -> dict[str, Any]:
        _require_scope('read')
        cleaned = (query or '').strip()
        if not cleaned:
            raise ToolError('query must not be empty.')
        n = max(1, min(20, int(limit)))
        try:
            results = _search_youtube(cleaned, n)
        except Exception as exc:  # noqa: BLE001 - return clean MCP tool error
            raise ToolError(f'Search failed: {exc}') from exc
        return {'ok': True, 'query': cleaned, 'count': len(results), 'results': results}

    return mcp


def _transport_security_settings():
    from mcp.server.transport_security import TransportSecuritySettings

    allowed_hosts = [
        '127.0.0.1',
        '127.0.0.1:*',
        'localhost',
        'localhost:*',
        '[::1]',
        '[::1]:*',
        'testserver',
        'downloader.humza.website',
        'downloader.humza.website:*',
    ]
    pub_host = urlparse(files.public_base_url()).hostname
    if pub_host and pub_host not in allowed_hosts:
        allowed_hosts.extend([pub_host, f'{pub_host}:*'])
    extra_hosts = (os.environ.get('YTDLP_MCP_ALLOWED_HOSTS') or '').strip()
    for host in extra_hosts.split(','):
        h = host.strip()
        if h and h not in allowed_hosts:
            allowed_hosts.append(h)

    allowed_origins = [
        'http://127.0.0.1:*',
        'http://localhost:*',
        'http://[::1]:*',
        'https://downloader.humza.website',
        'https://humza.website',
        'https://www.humza.website',
    ]
    pub_url = files.public_base_url()
    if pub_url and pub_url not in allowed_origins:
        allowed_origins.append(pub_url)

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
        validate_host=True,
        validate_origin=True,
    )


class McpRuntime:
    """Owns the MCP server and manages per-lifespan ``StreamableHTTPSessionManager``."""

    def __init__(self) -> None:
        self.mcp = build_mcp_server()
        self._session_manager = None

    @contextlib.asynccontextmanager
    async def lifespan(self):
        from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

        # Run initial retention cleanup when the server starts.
        limits = mcp_limits()
        deleted = storage.cleanup_expired_files(limits['retention_days'])
        if deleted:
            audit.log_event(
                'retention_cleanup',
                agent='system',
                deleted_count=len(deleted),
                retention_days=limits['retention_days'],
            )

        manager = StreamableHTTPSessionManager(
            app=self.mcp._lowlevel_server,
            event_store=None,
            json_response=True,
            stateless=True,
            security_settings=_transport_security_settings(),
        )
        self._session_manager = manager
        async with manager.run():
            try:
                yield
            finally:
                self._session_manager = None

    async def handle_asgi(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope['type'] != 'http':
            await Response(status_code=404)(scope, receive, send)
            return

        request = Request(scope, receive)
        auth_header = request.headers.get('authorization')
        identity = authenticate_bearer(auth_header)
        if identity is None:
            response = JSONResponse(
                {'error': 'unauthorized', 'detail': 'Valid Bearer token required.'},
                status_code=401,
                headers={'WWW-Authenticate': 'Bearer realm="yt-dlp studio mcp"'},
            )
            await response(scope, receive, send)
            return

        limits = mcp_limits()
        allowed, retry_after = request_limiter.check(
            identity.agent, limits['rate_limit_per_min']
        )
        if not allowed:
            response = JSONResponse(
                {'error': 'rate_limited', 'detail': f'Rate limit exceeded. Retry after {retry_after}s.'},
                status_code=429,
                headers={'Retry-After': str(retry_after)},
            )
            await response(scope, receive, send)
            return

        if self._session_manager is None:
            response = JSONResponse(
                {'error': 'unavailable', 'detail': 'MCP server is not started.'},
                status_code=503,
            )
            await response(scope, receive, send)
            return

        # Set contextvar before delegating so the stateless task inherits it.
        token = current_agent.set(identity)
        try:
            await self._session_manager.handle_request(scope, receive, send)
        finally:
            current_agent.reset(token)


mcp_runtime = McpRuntime()
