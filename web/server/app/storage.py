"""Filesystem helpers for the download directory (path-traversal safe)."""

from __future__ import annotations

import re
import time
from pathlib import Path
from collections.abc import Iterable

from app.engine import _download_dir

_SKIP_DIRS = {'.git', '__pycache__', 'node_modules'}
_AUDIO_EXT = {'.m4a', '.mp3', '.opus', '.ogg', '.flac', '.wav', '.aac', '.webm'}
_DRIVE_RE = re.compile(r'^[A-Za-z]:')


def download_dir() -> Path:
    path = _download_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_join(relative: str) -> Path:
    """Resolve ``relative`` under the download dir, rejecting escapes."""
    root = download_dir()
    text = (relative or '').replace('\\', '/')
    # Reject absolute paths outright instead of silently re-rooting them under
    # the download directory (a leading slash used to be stripped).
    if text.startswith('/') or _DRIVE_RE.match(text):
        raise ValueError('Absolute paths are not allowed')
    candidate = (root / text).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError('Path escapes the download directory')
    return candidate


def _file_info(path: Path) -> dict[str, object]:
    stat = path.stat()
    ext = path.suffix.lower()
    return {
        'name': path.name,
        'relpath': path.relative_to(download_dir()).as_posix(),
        'size': stat.st_size,
        'mtime': int(stat.st_mtime),
        'ext': ext.lstrip('.'),
        'kind': 'audio' if ext in _AUDIO_EXT else 'video' if ext in {'.mp4', '.mkv', '.mov', '.avi', '.flv'} else 'other',
    }


def describe_file(path: Path) -> dict[str, object]:
    """Metadata for one file inside the download dir (hidden files excluded)."""
    resolved = path.resolve()
    rel = resolved.relative_to(download_dir())
    if any(part.startswith('.') for part in rel.parts):
        raise ValueError('Hidden file')
    return _file_info(resolved)


def list_files() -> list[dict[str, object]]:
    root = download_dir()
    files: list[dict[str, object]] = []
    for path in root.rglob('*'):
        if not path.is_file() or path.name.endswith(('.part', '.ytdl', '.temp')):
            continue
        rel = path.relative_to(root)
        if any(part.startswith('.') for part in rel.parts) or any(part in _SKIP_DIRS for part in rel.parts):
            continue
        try:
            files.append(_file_info(path))
        except OSError:
            continue
    files.sort(key=lambda item: int(item['mtime']), reverse=True)
    return files


def files_since(started_at: float, extensions: Iterable[str] | None = None) -> list[dict[str, object]]:
    """Files written after a job started (used as a fallback file collector)."""
    allowed = {e.lower().lstrip('.') for e in extensions} if extensions else None
    result: list[dict[str, object]] = []
    cutoff = started_at - 2
    for item in list_files():
        if int(item['mtime']) < cutoff:
            continue
        if allowed is not None and item['ext'] not in allowed:
            continue
        result.append(item)
    return result


def job_log_path(job_id: str) -> Path:
    logs = download_dir() / '.logs'
    logs.mkdir(parents=True, exist_ok=True)
    return logs / f'{job_id}.log'


def append_job_log(job_id: str, text: str) -> None:
    try:
        path = job_log_path(job_id)
        with path.open('a', encoding='utf-8', errors='replace') as handle:
            handle.write(text)
    except OSError:
        pass


def human_bytes(value: int | float | None) -> str:
    if not value:
        return '0 B'
    n = float(value)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return f'{n:.1f} {unit}'
        n /= 1024
    return f'{n:.1f} TB'


def now() -> float:
    return time.time()
