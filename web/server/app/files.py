"""Browse, download and delete produced files inside the download directory."""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app import storage

router = APIRouter()
logger = logging.getLogger(__name__)

_EPHEMERAL_SIGNING_SECRET = secrets.token_urlsafe(32)
_WARNED_EPHEMERAL_SECRET = False

DEFAULT_LINK_TTL_SEC = 3600
MAX_LINK_TTL_SEC = 3600
MIN_LINK_TTL_SEC = 60


def signing_secret() -> bytes:
    """HMAC secret for short-lived signed file URLs (``YTDLP_SIGNING_SECRET``)."""
    global _WARNED_EPHEMERAL_SECRET
    configured = (
        os.environ.get('YTDLP_SIGNING_SECRET')
        or os.environ.get('YTDLP_MCP_SIGNING_SECRET')
        or ''
    ).strip()
    if configured:
        return configured.encode('utf-8')
    if not _WARNED_EPHEMERAL_SECRET:
        _WARNED_EPHEMERAL_SECRET = True
        logger.warning(
            'YTDLP_SIGNING_SECRET is not set; using an ephemeral secret '
            '(signed links will stop working after restart).'
        )
    return _EPHEMERAL_SIGNING_SECRET.encode('utf-8')


def public_base_url() -> str:
    raw = (os.environ.get('YTDLP_PUBLIC_BASE_URL') or 'https://downloader.humza.website').strip()
    return raw.rstrip('/')


def sign_file_token(file_id: str, expires_at: int) -> str:
    payload = f'{file_id}:{expires_at}'.encode('utf-8')
    return hmac.new(signing_secret(), payload, hashlib.sha256).hexdigest()


def verify_file_signature(file_id: str, expires_at: int, sig: str) -> bool:
    if not file_id or not sig or expires_at < int(time.time()):
        return False
    expected = sign_file_token(file_id, expires_at)
    return hmac.compare_digest(expected, sig.strip().lower())


def build_signed_file_url(file_id: str, expires_in_seconds: int = DEFAULT_LINK_TTL_SEC) -> dict[str, object]:
    ttl = max(MIN_LINK_TTL_SEC, min(MAX_LINK_TTL_SEC, int(expires_in_seconds)))
    expires_at = int(time.time()) + ttl
    sig = sign_file_token(file_id, expires_at)
    query = urlencode({'exp': str(expires_at), 'sig': sig})
    return {
        'url': f'{public_base_url()}/api/files/signed/{file_id}?{query}',
        'expires_at': expires_at,
        'expires_in_seconds': ttl,
    }


@router.get('/files')
def api_files() -> dict[str, object]:
    files = storage.list_files()
    return {
        'ok': True,
        'dir': str(storage.download_dir()),
        'count': len(files),
        'total_size': sum(int(item['size']) for item in files),
        'files': files,
    }


@router.get('/files/signed/{file_id}')
def api_file_signed_download(
    file_id: str,
    exp: int = Query(...),
    sig: str = Query(min_length=1),
) -> FileResponse:
    if not verify_file_signature(file_id, exp, sig):
        raise HTTPException(status_code=403, detail='Invalid or expired download link')
    resolved = storage.resolve_file_id(file_id)
    if resolved is None:
        raise HTTPException(status_code=404, detail='File not found')
    _, target = resolved
    return FileResponse(target, filename=target.name)


@router.get('/files/download')
def api_file_download(path: str = Query(min_length=1)) -> FileResponse:
    try:
        target = storage.safe_join(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail='File not found')
    return FileResponse(target, filename=target.name)


@router.delete('/files')
def api_file_delete(path: str = Query(min_length=1)) -> dict[str, object]:
    try:
        target = storage.safe_join(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail='File not found')
    try:
        target.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f'Could not delete file: {exc}') from exc
    return {'ok': True, 'deleted': str(Path(target).name)}
