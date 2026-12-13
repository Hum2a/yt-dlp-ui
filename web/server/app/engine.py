"""Pick which yt-dlp engine the web app runs against.

The fork ships a copy of ``yt_dlp`` at the repository root, but a stale bundled
copy cannot download from sites that changed after the fork was cut.  When a
newer ``yt-dlp`` is installed in the server environment we prefer it; set
``YTDLP_ENGINE=bundled`` to force the in-repo copy or ``YTDLP_ENGINE=installed``
to require the installed package.
"""

from __future__ import annotations

import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
_BUNDLED_VERSION_FILE = REPO_ROOT / 'yt_dlp' / 'version.py'
_VERSION_RE = re.compile(r"^__version__\s*=\s*'([^']+)'", re.MULTILINE)


def _version_tuple(value: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in value.replace('-', '.').split('.'):
        match = re.match(r'^\d+', chunk)
        if not match:
            break
        parts.append(int(match.group(0)))
    return tuple(parts)


def _bundled_version() -> str | None:
    try:
        text = _BUNDLED_VERSION_FILE.read_text(encoding='utf-8')
    except OSError:
        return None
    match = _VERSION_RE.search(text)
    return match.group(1) if match else None


def _installed_version() -> str | None:
    try:
        return importlib.metadata.version('yt-dlp')
    except importlib.metadata.PackageNotFoundError:
        return None


@lru_cache(maxsize=1)
def configure_engine() -> dict[str, object]:
    """Put the chosen engine on ``sys.path`` and return information about it."""
    bundled = _bundled_version()
    installed = _installed_version()
    mode = (os.environ.get('YTDLP_ENGINE') or 'auto').strip().lower()

    repo = str(REPO_ROOT)
    if repo in sys.path:
        sys.path.remove(repo)

    if mode == 'bundled':
        source = 'bundled'
    elif mode == 'installed':
        source = 'installed'
    else:
        source = 'bundled'
        if installed and bundled:
            if _version_tuple(installed) > _version_tuple(bundled):
                source = 'installed'
        elif installed and not bundled:
            source = 'installed'
        elif not bundled and not installed:
            source = 'installed'

    if source == 'bundled':
        sys.path.insert(0, repo)

    version = bundled if source == 'bundled' else installed
    return {
        'source': source,
        'version': version,
        'bundled_version': bundled,
        'installed_version': installed,
        'repo_root': repo if source == 'bundled' else None,
        'mode': mode,
    }


@lru_cache(maxsize=1)
def ffmpeg_info() -> dict[str, object]:
    """Detect FFmpeg in the environment (needed for merging and audio extraction)."""
    candidates: list[str] = []
    configured = (os.environ.get('YTDLP_FFMPEG_LOCATION') or '').strip()
    if configured:
        candidates.append(configured)
    found = shutil.which('ffmpeg')
    if found:
        candidates.append(found)

    # ``imageio-ffmpeg`` ships a static binary; use it when the host has none.
    try:
        import imageio_ffmpeg

        candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:  # noqa: BLE001 - optional dependency
        pass

    for candidate in candidates:
        path = Path(candidate)
        exe = path / 'ffmpeg.exe' if path.is_dir() else path
        if not exe.exists():
            continue
        try:
            proc = subprocess.run(
                [str(exe), '-version'],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        first = (proc.stdout or proc.stderr or '').splitlines()
        return {
            'available': proc.returncode == 0,
            'path': str(exe),
            'version': first[0][:160] if first else None,
        }

    return {'available': False, 'path': None, 'version': None}


def runtime_info() -> dict[str, object]:
    engine = configure_engine()
    return {
        'engine': engine,
        'ffmpeg': ffmpeg_info(),
        'download_dir': str(_download_dir()),
        'platform': sys.platform,
        'python': sys.version.split()[0],
    }


def _download_dir() -> Path:
    raw = (os.environ.get('YTDLP_DOWNLOAD_DIR') or '').strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return (Path(__file__).resolve().parents[1] / 'data' / 'downloads').resolve()
