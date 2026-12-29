"""Real metadata preview using yt-dlp (no download)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.terminal import _URL_RE

router = APIRouter()

_MAX_URLS = 8
_MAX_ENTRIES = 200
_MAX_FORMATS = 80


class PreviewBody(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=16)


def _fmt_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _thumbnails(info: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for thumb in (info.get('thumbnails') or [])[-12:]:
        if not isinstance(thumb, dict) or not thumb.get('url'):
            continue
        out.append(
            {
                'url': thumb.get('url'),
                'width': _fmt_int(thumb.get('width')),
                'height': _fmt_int(thumb.get('height')),
                'preference': thumb.get('preference'),
            }
        )
    return out


def _format_summary(fmt: dict[str, Any]) -> dict[str, Any]:
    height = _fmt_int(fmt.get('height'))
    filesize = _fmt_int(fmt.get('filesize')) or _fmt_int(fmt.get('filesize_approx'))
    return {
        'format_id': fmt.get('format_id'),
        'ext': fmt.get('ext'),
        'height': height,
        'fps': _fmt_int(fmt.get('fps')),
        'vcodec': fmt.get('vcodec'),
        'acodec': fmt.get('acodec'),
        'filesize': filesize,
        'tbr': round(float(fmt['tbr']), 1) if fmt.get('tbr') else None,
        'abr': round(float(fmt['abr']), 1) if fmt.get('abr') else None,
        'format_note': fmt.get('format_note'),
        'protocol': fmt.get('protocol'),
        'resolution': fmt.get('resolution'),
    }


def _entry_summary(entry: dict[str, Any], index: int) -> dict[str, Any]:
    return {
        'index': index,
        'id': entry.get('id'),
        'title': entry.get('title'),
        'duration': _fmt_int(entry.get('duration')),
        'url': entry.get('url') or entry.get('webpage_url'),
        'uploader': entry.get('uploader') or entry.get('channel'),
        'thumbnails': _thumbnails(entry)[-3:],
    }


def _normalise(info: dict[str, Any], source_url: str) -> dict[str, Any]:
    entries = info.get('entries')
    if entries is not None:
        flat = [entry for entry in entries if isinstance(entry, dict)]
        return {
            'ok': True,
            'kind': 'playlist',
            'id': info.get('id'),
            'title': info.get('title'),
            'uploader': info.get('uploader') or info.get('channel'),
            'description': (info.get('description') or '')[:600],
            'webpage_url': info.get('webpage_url') or source_url,
            'thumbnail': info.get('thumbnail'),
            'item_count': len(flat),
            'entries': [_entry_summary(entry, i + 1) for i, entry in enumerate(flat[:_MAX_ENTRIES])],
            'entries_truncated': len(flat) > _MAX_ENTRIES,
        }

    formats = [f for f in (info.get('formats') or []) if isinstance(f, dict)]
    formats.sort(
        key=lambda f: (
            _fmt_int(f.get('height')) or 0,
            float(f.get('tbr') or 0),
        ),
        reverse=True,
    )
    return {
        'ok': True,
        'kind': 'video',
        'id': info.get('id'),
        'title': info.get('title'),
        'uploader': info.get('uploader') or info.get('channel'),
        'channel_url': info.get('channel_url'),
        'duration': _fmt_int(info.get('duration')),
        'view_count': _fmt_int(info.get('view_count')),
        'like_count': _fmt_int(info.get('like_count')),
        'upload_date': info.get('upload_date'),
        'live_status': info.get('live_status'),
        'description': (info.get('description') or '')[:600],
        'webpage_url': info.get('webpage_url') or source_url,
        'thumbnail': info.get('thumbnail'),
        'thumbnails': _thumbnails(info),
        'format_count': len(formats),
        'formats': [_format_summary(f) for f in formats[:_MAX_FORMATS]],
        'subtitles': sorted((info.get('subtitles') or {}).keys()),
        'automatic_captions': sorted((info.get('automatic_captions') or {}).keys())[:20],
    }


def extract_preview(url: str, *, ydl: Any = None) -> dict[str, Any]:
    """Fetch normalised video/playlist metadata for one URL without downloading."""
    import yt_dlp

    def _run(client: Any) -> dict[str, Any]:
        try:
            info = client.extract_info(url, download=False)
        except Exception as exc:  # noqa: BLE001 - report per URL to the caller
            return {'ok': False, 'kind': 'error', 'url': url, 'error': str(exc)}
        if not info:
            return {'ok': False, 'kind': 'error', 'url': url, 'error': 'No metadata returned'}
        normalised = _normalise(info, url)
        normalised['url'] = url
        return normalised

    if ydl is not None:
        return _run(ydl)

    opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'noprogress': True,
        'extract_flat': 'in_playlist',
        'socket_timeout': 25,
        'cachedir': False,
        'ignoreerrors': True,
    }
    with yt_dlp.YoutubeDL(opts) as client:
        return _run(client)


@router.post('/preview')
def api_preview(body: PreviewBody) -> dict[str, Any]:
    urls = [url.strip() for url in body.urls if url.strip()]
    for url in urls:
        if not _URL_RE.match(url):
            raise HTTPException(status_code=400, detail=f'Only http(s) URLs are allowed: {url[:120]!r}')
    urls = urls[:_MAX_URLS]
    if not urls:
        raise HTTPException(status_code=400, detail='No URLs supplied.')

    import yt_dlp

    opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'noprogress': True,
        'extract_flat': 'in_playlist',
        'socket_timeout': 25,
        'cachedir': False,
        'ignoreerrors': True,
    }

    items: list[dict[str, Any]] = []
    with yt_dlp.YoutubeDL(opts) as ydl:
        for url in urls:
            items.append(extract_preview(url, ydl=ydl))

    return {'ok': True, 'items': items}
