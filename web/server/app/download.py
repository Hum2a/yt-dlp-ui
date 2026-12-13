"""Download API: start jobs, poll progress, cancel and remove them."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import jobs, storage
from app.engine import ffmpeg_info
from app.terminal import _URL_RE

router = APIRouter()
logger = logging.getLogger(__name__)


class DownloadBody(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=16)
    """Allowlisted YoutubeDL options (see ``app.ydl_opts``)."""
    options: dict[str, Any] = Field(default_factory=dict)


def _validate_urls(urls: list[str]) -> None:
    for url in urls:
        if not _URL_RE.match(url):
            raise HTTPException(
                status_code=400,
                detail=f'Only http(s) URLs are allowed: {url[:120]!r}',
            )


@router.post('/download')
def start_download(body: DownloadBody) -> dict[str, Any]:
    urls = [url.strip() for url in body.urls if url.strip()]
    _validate_urls(urls)
    if not urls:
        raise HTTPException(status_code=400, detail='No URLs supplied.')
    if len(body.options) > 120:
        raise HTTPException(status_code=400, detail='Too many option keys.')
    if body.options.get('extract_audio') and not ffmpeg_info()['available']:
        raise HTTPException(
            status_code=400,
            detail='Audio extraction needs FFmpeg on the server. Install FFmpeg or use the '
            '"Audio only (no remux)" format preset instead.',
        )

    job = jobs.start_job(urls, dict(body.options))
    return {
        'ok': True,
        'accepted': True,
        'job': job.snapshot(detail=True),
        'url_count': len(urls),
        'output_dir': str(storage.download_dir()),
        'log_file': str(storage.job_log_path(job.id)),
        'message': 'Download queued. Watch progress on the Jobs page.',
    }


@router.get('/jobs')
def api_jobs() -> dict[str, Any]:
    return {'ok': True, 'jobs': jobs.list_jobs()}


@router.get('/jobs/{job_id}')
def api_job(job_id: str) -> dict[str, Any]:
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail='Job not found')
    return {'ok': True, 'job': job.snapshot(detail=True)}


@router.post('/jobs/{job_id}/cancel')
def api_job_cancel(job_id: str) -> dict[str, Any]:
    job = jobs.cancel_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail='Job not found')
    return {'ok': True, 'job': job.snapshot(detail=True)}


@router.delete('/jobs/{job_id}')
def api_job_delete(job_id: str) -> dict[str, Any]:
    if not jobs.delete_job(job_id):
        raise HTTPException(status_code=409, detail='Job is still running or does not exist')
    return {'ok': True, 'id': job_id}
