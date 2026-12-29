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
import html
import json
import logging
import os
import re
import tempfile
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import Receive, Scope, Send

from app import audit, files, jobs, preview, storage, terminal
from app.engine import ffmpeg_info, runtime_info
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
        'max_playlist_items': _env_int('YTDLP_MCP_MAX_PLAYLIST_ITEMS', 20),
        'max_disk_mb': _env_int('YTDLP_MCP_MAX_DISK_MB', 10240),
        'retention_days': _env_float('YTDLP_MCP_RETENTION_DAYS', 7.0),
    }


_VIDEO_FORMATS = frozenset({'mp4', 'mkv', 'webm', 'mov', 'flv', 'avi'})
_AUDIO_FORMATS = frozenset({'best', 'mp3', 'm4a', 'opus', 'vorbis', 'wav', 'flac', 'alac', 'aac'})
_ALLOWED_OPTION_KEYS = frozenset(
    {
        'format_preset',
        'format_custom',
        'noplaylist',
        'playlist_items',
        'merge_output_format',
        'prefer_free_formats',
        'restrictfilenames',
        'writesubtitles',
        'writeautomaticsub',
        'subtitleslangs',
        'embedsubtitles',
        'writethumbnail',
        'embedthumbnail',
        'writeinfojson',
        'writedescription',
        'use_download_archive',
        'no_sponsorblock',
        'sponsorblock_mark',
        'sponsorblock_remove',
        'sponsorblock_chapter_title',
        'extract_audio',
        'audio_codec',
        'audio_quality',
        'proxy',
        'socket_timeout',
        'retries',
        'fragment_retries',
        'concurrent_fragment_downloads',
        'geo_bypass',
        'geo_bypass_country',
        'extra_options',
    }
)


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
        'channel_url': raw.get('channel_url'),
        'description': raw.get('description'),
        'duration': raw.get('duration'),
        'view_count': raw.get('view_count'),
        'like_count': raw.get('like_count'),
        'upload_date': raw.get('upload_date'),
        'thumbnail': raw.get('thumbnail'),
        'thumbnails': raw.get('thumbnails'),
        'live_status': raw.get('live_status'),
    }
    if raw.get('kind') == 'playlist':
        base['item_count'] = raw.get('item_count')
        base['entries'] = raw.get('entries', [])[:50]
        base['entries_truncated'] = raw.get('entries_truncated', False)
    else:
        base['format_count'] = raw.get('format_count', 0)
        base['formats'] = raw.get('formats', [])[:40]
        base['subtitles'] = raw.get('subtitles', [])
        base['automatic_captions'] = raw.get('automatic_captions', [])
    return base


def _estimate_playlist_selection(spec: str, total: int) -> int:
    selected: set[int] = set()
    for part in spec.split(','):
        token = part.strip()
        if not token:
            continue
        if ':' in token:
            bits = token.split(':')
            try:
                start = int(bits[0]) if bits[0] else 1
                stop = int(bits[1]) if len(bits) > 1 and bits[1] else total
                step = int(bits[2]) if len(bits) > 2 and bits[2] else 1
            except ValueError:
                return total
            if step <= 0:
                continue
            start = max(1, start)
            stop = min(total, stop)
            selected.update(range(start, stop + 1, step))
        elif '-' in token:
            a, _, b = token.partition('-')
            try:
                start = max(1, int(a))
                stop = min(total, int(b))
            except ValueError:
                return total
            selected.update(range(start, stop + 1))
        else:
            try:
                idx = int(token)
            except ValueError:
                return total
            if 1 <= idx <= total:
                selected.add(idx)
    return len(selected)


def _clean_subtitle_text(raw_text: str) -> str:
    """Convert VTT/SRT subtitle content into deduplicated plain text."""
    lines: list[str] = []
    seen_recent: list[str] = []
    for raw in raw_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith(('WEBVTT', 'NOTE ', 'KIND:', 'LANGUAGE:')):
            continue
        if re.fullmatch(r'\d+', line):
            continue
        if '-->' in line:
            continue
        # Strip inline VTT/SRT markup tags and decode HTML entities.
        line = re.sub(r'<[^>]+>', '', line)
        line = html.unescape(line).strip()
        if not line:
            continue
        if seen_recent and seen_recent[-1] == line:
            continue
        seen_recent.append(line)
        if len(seen_recent) > 4:
            seen_recent.pop(0)
        lines.append(line)
    return '\n'.join(lines)


def _fetch_subtitles(url: str, *, lang: str = 'en', auto: bool = True) -> dict[str, Any]:
    import yt_dlp

    safe_lang = re.sub(r'[^A-Za-z0-9._\-*]', '', (lang or 'en').strip())[:32] or 'en'
    with tempfile.TemporaryDirectory(prefix='ytdlp_mcp_subs_') as tmpdir:
        tmp_path = Path(tmpdir)
        opts: dict[str, Any] = {
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
            'noprogress': True,
            'writesubtitles': True,
            'writeautomaticsub': bool(auto),
            'subtitleslangs': [safe_lang],
            'subtitlesformat': 'vtt/srt/best',
            'paths': {'home': str(tmp_path)},
            'outtmpl': {'default': '%(id)s.%(ext)s'},
            'socket_timeout': 25,
            'cachedir': False,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True) or {}
        sub_files = sorted(
            p for p in tmp_path.iterdir()
            if p.is_file() and p.suffix.lower() in ('.vtt', '.srt', '.ttml', '.srv1', '.srv2', '.srv3')
        )
        if not sub_files:
            return {
                'ok': False,
                'error': f'No subtitles found for lang={safe_lang!r} (auto={auto}).',
                'available_subtitles': sorted((info.get('subtitles') or {}).keys()),
                'available_automatic_captions': sorted((info.get('automatic_captions') or {}).keys())[:25],
            }
        chosen = sub_files[0]
        raw_content = chosen.read_text(encoding='utf-8', errors='replace')
        text = _clean_subtitle_text(raw_content)
        return {
            'ok': True,
            'title': info.get('title'),
            'id': info.get('id'),
            'lang': safe_lang,
            'filename': chosen.name,
            'text': text,
            'available_subtitles': sorted((info.get('subtitles') or {}).keys()),
            'available_automatic_captions': sorted((info.get('automatic_captions') or {}).keys())[:25],
        }


def _build_download_options(
    *,
    kind: str,
    quality: str | None,
    fmt: str | None,
    start_sec: float | None,
    end_sec: float | None,
    max_filesize_bytes: int,
    allow_playlist: bool = False,
    playlist_items: str | None = None,
    extra_user_options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from mcp.server.mcpserver.exceptions import ToolError

    has_ffmpeg = bool(ffmpeg_info()['available'])
    opts: dict[str, Any] = {
        'noplaylist': not allow_playlist,
    }
    if allow_playlist and playlist_items:
        opts['playlist_items'] = playlist_items.strip()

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
        if f and f not in _AUDIO_FORMATS:
            raise ToolError(
                f'For audio downloads, format must be one of: {", ".join(sorted(_AUDIO_FORMATS))}.'
            )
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
        if f and f not in _VIDEO_FORMATS:
            raise ToolError(
                f'For video downloads, format must be one of: {", ".join(sorted(_VIDEO_FORMATS))}.'
            )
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
        opts['merge_output_format'] = f or 'mp4'

    # Merge allowlisted UI options from ``options`` if provided.
    if extra_user_options is not None:
        if not isinstance(extra_user_options, dict):
            raise ToolError('options must be a JSON object.')
        for key, value in extra_user_options.items():
            if key not in _ALLOWED_OPTION_KEYS:
                raise ToolError(f'Unsupported option key: {key!r}.')
            if key == 'extra_options' and isinstance(value, dict):
                opts.setdefault('extra_options', {})
                if isinstance(opts['extra_options'], dict):
                    opts['extra_options'].update(value)
                else:
                    opts['extra_options'] = dict(value)
            else:
                opts[key] = value

    # Always enforce the server's max_filesize safety cap.
    merged_extra = dict(opts.get('extra_options') or {}) if isinstance(opts.get('extra_options'), dict) else {}
    req_max = merged_extra.get('max_filesize')
    if isinstance(req_max, (int, float)) and 0 < req_max < max_filesize_bytes:
        merged_extra['max_filesize'] = int(req_max)
    else:
        merged_extra['max_filesize'] = max_filesize_bytes
    opts['extra_options'] = merged_extra

    if opts.get('extract_audio') and not has_ffmpeg:
        raise ToolError('Audio extraction requires FFmpeg on the server.')
    if opts.get('embedsubtitles') and not has_ffmpeg:
        raise ToolError('Embedding subtitles requires FFmpeg on the server.')
    if opts.get('embedthumbnail') and not has_ffmpeg:
        raise ToolError('Embedding thumbnails requires FFmpeg on the server.')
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
        description='Remote media info, subtitles, search, downloads, job control, file management, and gated read-only yt-dlp queries.',
        instructions=(
            'Use get_video_info, get_subtitles, or search to inspect media before downloading. '
            'download queues single, batch, or playlist jobs (with full allowlisted options including '
            'subtitles, SponsorBlock, format_custom, thumbnails, metadata, and network flags) and returns job_id. '
            'Poll get_job until completed, then call get_file_link(file_id) for a short-lived HTTPS download URL. '
            'Use cancel_job/delete_job to manage jobs, get_runtime/get_storage_status for server health, and '
            'ytdlp_query (requires "cli" scope) for read-only yt-dlp inspection flags.'
        ),
        version='0.3.0',
    )

    @mcp.tool(
        name='get_video_info',
        description=(
            'Fetch rich metadata (title, channel, description, duration, views, likes, upload_date, '
            'formats, subtitles, automatic_captions, and thumbnails) for a URL without downloading.'
        ),
    )
    def get_video_info(url: str) -> dict[str, Any]:
        _require_scope('read')
        cleaned = _validate_url(url)
        raw = preview.extract_preview(cleaned)
        if not raw.get('ok'):
            raise ToolError(str(raw.get('error') or 'Could not fetch video info.'))
        return _video_info_payload(raw)

    @mcp.tool(
        name='get_subtitles',
        description='Fetch subtitles or auto-captions as clean plain text without downloading the media file.',
    )
    def get_subtitles(
        url: str,
        lang: str = 'en',
        auto: bool = True,
        max_chars: int = 20000,
    ) -> dict[str, Any]:
        _require_scope('read')
        cleaned = _validate_url(url)
        cap = max(500, min(100_000, int(max_chars)))
        try:
            res = _fetch_subtitles(cleaned, lang=lang, auto=auto)
        except Exception as exc:  # noqa: BLE001 - clean MCP error
            raise ToolError(f'Subtitle fetch failed: {exc}') from exc
        if not res.get('ok'):
            raise ToolError(str(res.get('error') or 'No subtitles available.'))
        text = str(res.get('text') or '')
        truncated = len(text) > cap
        if truncated:
            text = text[:cap]
        res['text'] = text
        res['truncated'] = truncated
        res['char_count'] = len(text)
        return res

    @mcp.tool(
        name='download',
        description=(
            'Queue a video or audio download job (single URL, batch urls, or playlist) and return job_id. '
            'Supports quality, format (mp4/mkv/webm/mov/flv/avi/mp3/m4a/opus/vorbis/wav/flac/alac/aac), '
            'optional start/end trim timestamps, allow_playlist/playlist_items, and full allowlisted options '
            '(subtitles, format_custom, SponsorBlock, thumbnails, metadata, proxy, retries, extra_options).'
        ),
    )
    def download(
        url: str | None = None,
        kind: Literal['video', 'audio'] = 'video',
        quality: str | None = None,
        format: str | None = None,
        start: str | float | None = None,
        end: str | float | None = None,
        urls: list[str] | None = None,
        allow_playlist: bool = False,
        playlist_items: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        identity = _require_scope('download')
        target_urls: list[str] = []
        if url:
            target_urls.append(_validate_url(url))
        if urls:
            for item in urls:
                cleaned_item = _validate_url(item)
                if cleaned_item not in target_urls:
                    target_urls.append(cleaned_item)
        if not target_urls:
            raise ToolError('Provide at least one URL via "url" or "urls".')
        if len(target_urls) > 16:
            raise ToolError('Too many URLs (max 16 per job).')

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

        first_title: str | None = None
        max_dur = limits['max_duration_sec']
        max_pl = limits['max_playlist_items']

        for target_url in target_urls:
            meta = preview.extract_preview(target_url)
            if not meta.get('ok'):
                raise ToolError(str(meta.get('error') or f'Could not inspect media URL: {target_url}'))
            if first_title is None:
                first_title = meta.get('title')
            if meta.get('kind') == 'playlist':
                if not allow_playlist:
                    raise ToolError(
                        'Playlist URL detected. Pass allow_playlist=true (and optionally playlist_items) to download playlists.'
                    )
                item_count = int(meta.get('item_count') or 0)
                if playlist_items:
                    est = _estimate_playlist_selection(playlist_items, item_count or max_pl)
                    if est > max_pl:
                        raise ToolError(
                            f'Selected playlist items ({est}) exceed max allowed ({max_pl}).'
                        )
                elif item_count > max_pl:
                    raise ToolError(
                        f'Playlist has {item_count} items (max {max_pl}). Pass playlist_items (e.g. "1-{max_pl}").'
                    )
                continue
            if meta.get('live_status') == 'is_live':
                raise ToolError('Live streams cannot be downloaded via MCP.')

            duration = meta.get('duration')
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
            allow_playlist=allow_playlist,
            playlist_items=playlist_items,
            extra_user_options=options,
        )

        def _on_finished(job: jobs.Job) -> None:
            snap = job.snapshot(detail=False)
            audit.log_event(
                'download_finished',
                agent=identity.agent,
                job_id=job.id,
                urls=target_urls,
                status=snap.get('status'),
                error=snap.get('error'),
                files=[item.get('name') for item in snap.get('files') or []],
            )

        job = jobs.start_job(target_urls, opts, agent=identity.agent, on_finished=_on_finished)
        effective_format = format or ('mp3' if kind == 'audio' else 'mp4')
        audit.log_event(
            'download_queued',
            agent=identity.agent,
            job_id=job.id,
            url=target_urls[0],
            urls=target_urls,
            title=first_title,
            kind=kind,
            quality=quality,
            format=effective_format,
            allow_playlist=allow_playlist,
            playlist_items=playlist_items,
            start=start,
            end=end,
        )
        return {
            'ok': True,
            'job_id': job.id,
            'status': job.status,
            'url': target_urls[0],
            'urls': target_urls,
            'title': first_title,
            'kind': kind,
            'quality': quality,
            'format': effective_format,
            'allow_playlist': allow_playlist,
            'playlist_items': playlist_items,
            'start': start_sec,
            'end': end_sec,
            'message': 'Download queued. Poll get_job(job_id) for progress and file_id.',
        }

    @mcp.tool(
        name='cancel_job',
        description='Cancel a queued or running download job. Requires the "download" scope.',
    )
    def cancel_job(job_id: str) -> dict[str, Any]:
        identity = _require_scope('download')
        job = jobs.cancel_job((job_id or '').strip())
        if job is None:
            raise ToolError(f'Job not found: {job_id}')
        audit.log_event('job_cancelled', agent=identity.agent, job_id=job.id)
        return {'ok': True, 'job': _job_summary(job.snapshot(detail=True))}

    @mcp.tool(
        name='delete_job',
        description='Remove a completed, failed, or cancelled job from history. Requires the "download" scope.',
    )
    def delete_job(job_id: str) -> dict[str, Any]:
        identity = _require_scope('download')
        cleaned_id = (job_id or '').strip()
        if not jobs.delete_job(cleaned_id):
            raise ToolError(f'Job is still running or does not exist: {cleaned_id}')
        audit.log_event('job_deleted', agent=identity.agent, job_id=cleaned_id)
        return {'ok': True, 'deleted_job_id': cleaned_id}

    @mcp.tool(
        name='get_runtime',
        description='Return server runtime info (yt-dlp engine version, FFmpeg status, Python, platform).',
    )
    def get_runtime() -> dict[str, Any]:
        _require_scope('read')
        return {'ok': True, **runtime_info()}

    @mcp.tool(
        name='get_storage_status',
        description='Return disk usage, file count, active job count, retention policy, and MCP safety limits.',
    )
    def get_storage_status() -> dict[str, Any]:
        _require_scope('read')
        limits = mcp_limits()
        all_files = storage.list_files()
        used = sum(int(item['size']) for item in all_files)
        cap = limits['max_disk_mb'] * 1024 * 1024
        return {
            'ok': True,
            'file_count': len(all_files),
            'used_bytes': used,
            'used_human': storage.human_bytes(used),
            'cap_bytes': cap,
            'cap_human': storage.human_bytes(cap),
            'active_jobs': jobs.active_job_count(),
            'limits': limits,
        }

    @mcp.tool(
        name='get_audit_log',
        description='Read recent MCP audit log entries (downloads, cancellations, deletions, queries; never secrets).',
    )
    def get_audit_log(limit: int = 50) -> dict[str, Any]:
        _require_scope('read')
        n = max(1, min(200, int(limit)))
        entries = audit.read_recent(n)
        return {'ok': True, 'count': len(entries), 'entries': entries}

    @mcp.tool(
        name='ytdlp_query',
        description=(
            'Run sanitized, read-only yt-dlp inspection arguments (no shell, no file writes, '
            'forces --simulate --skip-download --no-cache-dir). Requires the "cli" scope.'
        ),
    )
    def ytdlp_query(args: str) -> dict[str, Any]:
        from fastapi import HTTPException

        identity = _require_scope('cli')
        try:
            result = terminal.run_readonly_query(args)
        except HTTPException as exc:
            audit.log_event('ytdlp_query_rejected', agent=identity.agent, args=args[:200], error=str(exc.detail))
            raise ToolError(str(exc.detail)) from exc
        audit.log_event(
            'ytdlp_query',
            agent=identity.agent,
            argv=result.get('argv_display'),
            returncode=result.get('returncode'),
        )
        return {'ok': result.get('returncode') == 0, **result}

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

    # -- MCP Resources --------------------------------------------------
    @mcp.resource(
        'ytdlp://runtime',
        name='runtime',
        description='Current yt-dlp Studio runtime information (engine, FFmpeg, platform).',
        mime_type='application/json',
    )
    def resource_runtime() -> str:
        _require_scope('read')
        return json.dumps({'ok': True, **runtime_info()}, indent=2)

    @mcp.resource(
        'ytdlp://storage',
        name='storage',
        description='Disk usage, active jobs, retention policy, and MCP safety limits.',
        mime_type='application/json',
    )
    def resource_storage() -> str:
        _require_scope('read')
        limits = mcp_limits()
        all_files = storage.list_files()
        used = sum(int(item['size']) for item in all_files)
        return json.dumps(
            {
                'ok': True,
                'file_count': len(all_files),
                'used_bytes': used,
                'used_human': storage.human_bytes(used),
                'cap_bytes': limits['max_disk_mb'] * 1024 * 1024,
                'active_jobs': jobs.active_job_count(),
                'limits': limits,
            },
            indent=2,
        )

    @mcp.resource(
        'ytdlp://jobs',
        name='jobs',
        description='Recent download jobs (newest first).',
        mime_type='application/json',
    )
    def resource_jobs() -> str:
        _require_scope('read')
        items = [_job_summary(item) for item in jobs.list_jobs()[:50]]
        return json.dumps({'ok': True, 'count': len(items), 'jobs': items}, indent=2)

    @mcp.resource(
        'ytdlp://files',
        name='files',
        description='Downloaded files available in the library (newest first).',
        mime_type='application/json',
    )
    def resource_files() -> str:
        _require_scope('read')
        all_files = storage.list_files()
        return json.dumps(
            {
                'ok': True,
                'count': len(all_files),
                'total_size': sum(int(item['size']) for item in all_files),
                'files': all_files[:100],
            },
            indent=2,
        )

    # -- MCP Prompts ----------------------------------------------------
    @mcp.prompt(
        name='summarize_video',
        description='Inspect a video and summarize it using its metadata and subtitles.',
    )
    def prompt_summarize_video(url: str) -> str:
        return (
            f'Use get_video_info(url="{url}") and get_subtitles(url="{url}") '
            'to inspect this video without downloading it, then provide a concise summary with key timestamps or takeaways.'
        )

    @mcp.prompt(
        name='download_clip',
        description='Inspect a video, download a trimmed clip, and return a signed HTTPS link.',
    )
    def prompt_download_clip(url: str, start: str, end: str, kind: str = 'video') -> str:
        return (
            f'First call get_video_info(url="{url}") to confirm the title and duration. '
            f'Then call download(url="{url}", kind="{kind}", start="{start}", end="{end}"), '
            'poll get_job(job_id) until status is "completed", and return a signed HTTPS URL via get_file_link(file_id).'
        )

    @mcp.prompt(
        name='extract_audio',
        description='Download audio from a media URL and return a signed HTTPS download link.',
    )
    def prompt_extract_audio(url: str, format: str = 'mp3') -> str:
        return (
            f'Call get_video_info(url="{url}") to verify the track, then call '
            f'download(url="{url}", kind="audio", format="{format}"). '
            'Poll get_job(job_id) until completed and share the signed URL from get_file_link(file_id).'
        )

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

        # Restore persisted job history and run initial retention cleanup.
        jobs.load_persisted()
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
