"""In-process download queue with live progress, logs, cancellation and files."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import traceback
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app import storage
from app.engine import ffmpeg_info
from app.ydl_opts import build_ytdl_opts

logger = logging.getLogger(__name__)

_LOCK = threading.RLock()
_MAX_JOBS = 60
_LOG_LINES = 500


@dataclass
class Job:
    id: str
    urls: list[str]
    options: dict[str, Any]
    status: str = 'queued'
    stage: str = 'queued'
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    percent: float = 0.0
    downloaded_bytes: int = 0
    total_bytes: int | None = None
    speed: float | None = None
    eta: int | None = None
    title: str | None = None
    current_title: str | None = None
    current_filename: str | None = None
    playlist_index: int | None = None
    playlist_count: int | None = None
    error: str | None = None
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=_LOG_LINES))
    files: list[dict[str, Any]] = field(default_factory=list)
    agent: str | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def log(self, message: str) -> None:
        line = message.rstrip()
        if not line:
            return
        stamp = time.strftime('%H:%M:%S')
        with _LOCK:
            self.logs.append(f'[{stamp}] {line}')
        storage.append_job_log(self.id, f'[{stamp}] {line}\n')

    def add_file(self, path: Path) -> None:
        try:
            info = storage.describe_file(path)
        except (OSError, ValueError):
            return
        with _LOCK:
            known = {item['relpath'] for item in self.files}
            if info['relpath'] not in known:
                self.files.append(info)

    # -- yt-dlp hooks -------------------------------------------------
    def progress_hook(self, data: dict[str, Any]) -> None:
        from yt_dlp.utils import DownloadCancelled

        if self.cancel_event.is_set():
            raise DownloadCancelled('Cancelled by user')

        info = data.get('info_dict') or {}
        status = data.get('status')
        filename = data.get('filename') or info.get('filepath')
        downloaded = int(data.get('downloaded_bytes') or 0)
        total = data.get('total_bytes') or data.get('total_bytes_estimate')
        total = int(total) if total else None
        speed = data.get('speed')
        eta = data.get('eta')

        with _LOCK:
            self.status = 'running'
            if status == 'downloading':
                self.stage = 'downloading'
                self.downloaded_bytes = downloaded
                self.total_bytes = total
                self.speed = float(speed) if speed else None
                self.eta = int(eta) if eta else None
                index = info.get('playlist_index')
                count = info.get('n_entries') or info.get('playlist_count')
                if isinstance(index, int) and index > 0:
                    self.playlist_index = index
                if isinstance(count, int) and count > 0:
                    self.playlist_count = count
                fraction = (downloaded / total) if total else 0.0
                if self.playlist_index and self.playlist_count:
                    self.percent = round(
                        ((self.playlist_index - 1) + min(fraction, 1.0)) / self.playlist_count * 100,
                        1,
                    )
                else:
                    self.percent = round(min(fraction, 1.0) * 100, 1)
            elif status == 'finished':
                self.stage = 'processing'
                self.percent = 100.0 if not self.playlist_count else self.percent
                self.downloaded_bytes = downloaded or self.downloaded_bytes
                self.total_bytes = total or self.total_bytes
                self.speed = None
                self.eta = None
            if filename:
                self.current_filename = str(filename)
            title = info.get('title')
            if title:
                self.current_title = str(title)
                if not self.title:
                    self.title = str(title)

    def postprocessor_hook(self, data: dict[str, Any]) -> None:
        status = data.get('status')
        name = data.get('postprocessor') or 'post-processing'
        with _LOCK:
            if status == 'started':
                self.stage = f'post-processing ({name})'
            elif status == 'finished':
                self.stage = 'finalising'
                filepath = (data.get('info_dict') or {}).get('filepath')
                if filepath:
                    self.add_file(Path(filepath))

    def snapshot(self, *, detail: bool = True) -> dict[str, Any]:
        with _LOCK:
            payload: dict[str, Any] = {
                'id': self.id,
                'urls': list(self.urls),
                'status': self.status,
                'stage': self.stage,
                'created_at': self.created_at,
                'started_at': self.started_at,
                'finished_at': self.finished_at,
                'percent': round(self.percent, 1),
                'downloaded_bytes': self.downloaded_bytes,
                'total_bytes': self.total_bytes,
                'speed': self.speed,
                'eta': self.eta,
                'title': self.title,
                'current_title': self.current_title,
                'current_filename': self.current_filename,
                'playlist_index': self.playlist_index,
                'playlist_count': self.playlist_count,
                'error': self.error,
                'files': [dict(item) for item in self.files],
                'options': _redact(self.options),
            }
            if detail:
                payload['logs'] = list(self.logs)
            if self.agent:
                payload['agent'] = self.agent
            return payload


def _redact(options: dict[str, Any]) -> dict[str, Any]:
    safe = dict(options)
    proxy = safe.get('proxy')
    if isinstance(proxy, str) and '@' in proxy:
        scheme, _, rest = proxy.partition('://')
        host = rest.rsplit('@', 1)[-1]
        safe['proxy'] = f'{scheme}://***@{host}' if scheme else f'***@{host}'
    return safe


_JOBS: dict[str, Job] = {}
_PERSIST_MAX_LOGS = 120


def _jobs_store_path() -> Path:
    logs = storage.download_dir() / '.logs'
    logs.mkdir(parents=True, exist_ok=True)
    return logs / 'jobs.json'


def save_persisted() -> None:
    """Atomically write job metadata to ``.logs/jobs.json`` (no secrets)."""
    with _LOCK:
        records: list[dict[str, Any]] = []
        for job in sorted(_JOBS.values(), key=lambda j: j.created_at, reverse=True)[:_MAX_JOBS]:
            snap = job.snapshot(detail=True)
            snap['logs'] = list(snap.get('logs') or [])[-_PERSIST_MAX_LOGS:]
            records.append(snap)
        payload = json.dumps(records, ensure_ascii=False, separators=(',', ':'))
        target = _jobs_store_path()
        tmp = target.with_suffix('.json.tmp')
        try:
            tmp.write_text(payload, encoding='utf-8')
            os.replace(tmp, target)
        except OSError:
            logger.warning('Could not persist job state to %s', target)


def load_persisted() -> int:
    """Load persisted jobs from ``.logs/jobs.json``. Marks interrupted jobs failed."""
    target = _jobs_store_path()
    if not target.is_file():
        return 0
    try:
        raw = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return 0
    if not isinstance(raw, list):
        return 0

    loaded = 0
    changed = False
    with _LOCK:
        for item in raw[:_MAX_JOBS]:
            if not isinstance(item, dict):
                continue
            job_id = str(item.get('id') or '').strip()
            if not job_id or job_id in _JOBS:
                continue
            status = str(item.get('status') or 'failed')
            stage = str(item.get('stage') or status)
            error = item.get('error')
            finished_at = item.get('finished_at')
            if status in ('queued', 'running'):
                status = 'failed'
                stage = 'failed'
                error = error or 'Interrupted by server restart'
                finished_at = finished_at or time.time()
                changed = True
            job = Job(
                id=job_id,
                urls=[str(u) for u in (item.get('urls') or [])],
                options=dict(item.get('options') or {}),
                status=status,
                stage=stage,
                created_at=float(item.get('created_at') or time.time()),
                started_at=float(item['started_at']) if item.get('started_at') is not None else None,
                finished_at=float(finished_at) if finished_at is not None else None,
                percent=float(item.get('percent') or 0.0),
                downloaded_bytes=int(item.get('downloaded_bytes') or 0),
                total_bytes=int(item['total_bytes']) if item.get('total_bytes') is not None else None,
                title=item.get('title'),
                current_title=item.get('current_title'),
                current_filename=item.get('current_filename'),
                playlist_index=item.get('playlist_index'),
                playlist_count=item.get('playlist_count'),
                error=str(error) if error is not None else None,
                logs=deque((str(line) for line in (item.get('logs') or [])), maxlen=_LOG_LINES),
                files=[dict(f) for f in (item.get('files') or []) if isinstance(f, dict)],
                agent=item.get('agent'),
            )
            _JOBS[job.id] = job
            loaded += 1
    if changed:
        save_persisted()
    return loaded


def _prune() -> None:
    finished = [job for job in _JOBS.values() if job.status in ('completed', 'failed', 'cancelled')]
    finished.sort(key=lambda job: job.finished_at or job.created_at)
    while len(_JOBS) > _MAX_JOBS and finished:
        _JOBS.pop(finished.pop(0).id, None)


class _JobLogger:
    def __init__(self, job: Job) -> None:
        self.job = job

    def debug(self, message: str) -> None:
        text = str(message)
        if text.startswith('[debug] '):
            text = text[8:]
        if text.startswith('[download] ') and '%' in text:
            return
        self.job.log(text)

    def info(self, message: str) -> None:
        self.job.log(str(message))

    def warning(self, message: str) -> None:
        self.job.log(f'WARNING: {message}')

    def error(self, message: str) -> None:
        text = str(message)
        if text.startswith('ERROR: '):
            text = text[7:]
        self.job.log(f'ERROR: {text}')
        with _LOCK:
            self.job.error = text


def _walk_entries(info: dict[str, Any]):
    entries = info.get('entries')
    if entries:
        for entry in entries:
            if isinstance(entry, dict):
                yield from _walk_entries(entry)
    elif info:
        yield info


def _collect_files(job: Job, info: dict[str, Any] | None) -> None:
    if not info:
        return
    for entry in _walk_entries(info):
        candidates: list[str] = []
        filepath = entry.get('filepath')
        if filepath:
            candidates.append(str(filepath))
        for download in entry.get('requested_downloads') or []:
            if isinstance(download, dict) and download.get('filepath'):
                candidates.append(str(download['filepath']))
        moved = entry.get('__files_to_move')
        if isinstance(moved, dict):
            candidates.extend(str(path) for path in moved)
        for candidate in candidates:
            job.add_file(Path(candidate))


def _run(job: Job) -> None:
    with _LOCK:
        job.status = 'running'
        job.stage = 'starting'
        job.started_at = time.time()
    job.log(f'Starting download: {len(job.urls)} URL(s)')

    try:
        import yt_dlp

        opts = build_ytdl_opts(
            job.options,
            storage.download_dir(),
            ffmpeg_available=bool(ffmpeg_info()['available']),
        )
        if ffmpeg_info()['available'] and ffmpeg_info()['path']:
            opts['ffmpeg_location'] = ffmpeg_info()['path']
        opts['logger'] = _JobLogger(job)
        opts['progress_hooks'] = [job.progress_hook]
        opts['postprocessor_hooks'] = [job.postprocessor_hook]

        with yt_dlp.YoutubeDL(opts) as ydl:
            for url in job.urls:
                if job.cancel_event.is_set():
                    break
                job.log(f'Fetching {url}')
                info = ydl.extract_info(url, download=True)
                _collect_files(job, info)

        if job.cancel_event.is_set():
            with _LOCK:
                job.status = 'cancelled'
                job.stage = 'cancelled'
                job.error = job.error or 'Cancelled by user'
        else:
            with _LOCK:
                job.status = 'completed'
                job.stage = 'completed'
                job.percent = 100.0
                job.speed = None
                job.eta = None
            job.log('Download finished')
    except Exception as exc:  # noqa: BLE001 - surface every failure to the UI
        cancelled = exc.__class__.__name__ == 'DownloadCancelled'
        with _LOCK:
            job.status = 'cancelled' if cancelled else 'failed'
            job.stage = job.status
            job.error = str(exc) or job.status
        if cancelled:
            job.log('Cancelled by user')
        else:
            job.log(f'ERROR: {exc}')
            job.log(traceback.format_exc()[-4000:])
        logger.exception('download job %s failed', job.id)
    finally:
        with _LOCK:
            job.finished_at = time.time()
            job.speed = None
            job.eta = None
        if job.status in ('completed', 'cancelled'):
            # Drop intermediate files removed by post-processors (e.g. .webm -> .mp3)
            # and scan as a fallback because PP filenames can differ from the info dict.
            if job.started_at:
                for item in storage.files_since(job.started_at):
                    known = {entry['relpath'] for entry in job.files}
                    if item['relpath'] not in known:
                        with _LOCK:
                            job.files.append(item)
            with _LOCK:
                existing: list[dict[str, Any]] = []
                for entry in job.files:
                    try:
                        candidate = storage.safe_join(str(entry.get('relpath') or ''))
                        if candidate.is_file():
                            existing.append(entry)
                    except ValueError:
                        continue
                job.files = existing
        save_persisted()


def start_job(
    urls: list[str],
    options: dict[str, Any],
    *,
    agent: str | None = None,
    on_finished: Any = None,
) -> Job:
    job = Job(id=uuid.uuid4().hex[:10], urls=list(urls), options=dict(options), agent=agent)
    with _LOCK:
        _JOBS[job.id] = job
        _prune()
    save_persisted()

    def _runner() -> None:
        _run(job)
        if on_finished is not None:
            try:
                on_finished(job)
            except Exception:  # noqa: BLE001 - never crash worker thread on callback
                logger.exception('on_finished callback failed for job %s', job.id)

    thread = threading.Thread(target=_runner, args=(), name=f'ytdlp-{job.id}', daemon=True)
    thread.start()
    return job


def active_job_count() -> int:
    with _LOCK:
        return sum(1 for job in _JOBS.values() if job.status in ('queued', 'running'))


def list_jobs() -> list[dict[str, Any]]:
    with _LOCK:
        jobs = sorted(_JOBS.values(), key=lambda job: job.created_at, reverse=True)
        return [job.snapshot(detail=False) for job in jobs]


def get_job(job_id: str) -> Job | None:
    with _LOCK:
        return _JOBS.get(job_id)


def cancel_job(job_id: str) -> Job | None:
    job = get_job(job_id)
    if job is None:
        return None
    with _LOCK:
        if job.status in ('completed', 'failed', 'cancelled'):
            return job
        job.cancel_event.set()
        if job.status == 'queued':
            job.status = 'cancelled'
            job.stage = 'cancelled'
            job.finished_at = time.time()
        else:
            job.stage = 'cancelling'
    job.log('Cancel requested')
    save_persisted()
    return job


def delete_job(job_id: str) -> bool:
    with _LOCK:
        job = _JOBS.get(job_id)
        if job is None:
            return False
        if job.status in ('queued', 'running'):
            return False
        _JOBS.pop(job_id, None)
    save_persisted()
    return True
