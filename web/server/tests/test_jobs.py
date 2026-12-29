"""Tests for the in-process download queue.

yt-dlp itself is never run here: the worker is replaced with a small fake so
the tests stay offline and deterministic, while the queue, state changes and
HTTP routes are exercised for real.
"""

from __future__ import annotations

import time

import pytest

from app import jobs
from app.engine import configure_engine

configure_engine()  # puts the in-repo yt_dlp on sys.path for the hook tests

import yt_dlp  # noqa: E402


def wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def completed_run(monkeypatch):
    def fake_run(job):
        with jobs._LOCK:
            job.status = 'completed'
            job.stage = 'completed'
            job.percent = 100.0
            job.finished_at = time.time()

    monkeypatch.setattr(jobs, '_run', fake_run)
    return fake_run


@pytest.fixture
def stuck_run(monkeypatch):
    """A worker that stays 'running' until the test releases it."""
    release = __import__('threading').Event()

    def fake_run(job):
        with jobs._LOCK:
            job.status = 'running'
            job.stage = 'downloading'
            job.started_at = time.time()
        release.wait(5)
        with jobs._LOCK:
            job.status = 'cancelled' if job.cancel_event.is_set() else 'completed'
            job.finished_at = time.time()

    monkeypatch.setattr(jobs, '_run', fake_run)
    yield release
    release.set()


def test_snapshot_redacts_proxy_credentials():
    job = jobs.Job(id='abc', urls=['https://example.com'], options={'proxy': 'http://user:secret@host:8080'})
    assert job.snapshot()['options']['proxy'] == 'http://***@host:8080'


def test_snapshot_keeps_a_proxy_without_credentials():
    job = jobs.Job(id='abc', urls=['https://example.com'], options={'proxy': 'socks5://host:1080'})
    assert job.snapshot()['options']['proxy'] == 'socks5://host:1080'


def test_progress_hook_tracks_a_single_download():
    job = jobs.Job(id='abc', urls=['https://example.com'], options={})
    job.progress_hook(
        {
            'status': 'downloading',
            'downloaded_bytes': 500,
            'total_bytes': 1000,
            'speed': 2048,
            'eta': 30,
            'filename': 'clip.mp4',
            'info_dict': {'title': 'A clip'},
        },
    )
    snapshot = job.snapshot()
    assert snapshot['status'] == 'running'
    assert snapshot['stage'] == 'downloading'
    assert snapshot['percent'] == 50.0
    assert snapshot['speed'] == 2048.0
    assert snapshot['eta'] == 30
    assert snapshot['title'] == 'A clip'
    assert snapshot['current_filename'] == 'clip.mp4'

    job.progress_hook({'status': 'finished', 'downloaded_bytes': 1000})
    snapshot = job.snapshot()
    assert snapshot['stage'] == 'processing'
    assert snapshot['percent'] == 100.0
    assert snapshot['speed'] is None


def test_progress_hook_accounts_for_playlist_position():
    job = jobs.Job(id='abc', urls=['https://example.com'], options={})
    job.progress_hook(
        {
            'status': 'downloading',
            'downloaded_bytes': 50,
            'total_bytes': 100,
            'info_dict': {'playlist_index': 2, 'n_entries': 4},
        },
    )
    assert job.snapshot()['percent'] == 37.5
    assert job.snapshot()['playlist_index'] == 2
    assert job.snapshot()['playlist_count'] == 4


def test_progress_hook_raises_when_the_job_is_cancelled():
    job = jobs.Job(id='abc', urls=['https://example.com'], options={})
    job.cancel_event.set()
    with pytest.raises(yt_dlp.utils.DownloadCancelled):
        job.progress_hook({'status': 'downloading'})


def test_postprocessor_hook_collects_the_output_file(isolated_download_dir):
    output = isolated_download_dir / 'clip.mp4'
    output.write_bytes(b'data')
    job = jobs.Job(id='abc', urls=['https://example.com'], options={})

    job.postprocessor_hook({'status': 'started', 'postprocessor': 'Merger'})
    assert job.snapshot()['stage'] == 'post-processing (Merger)'

    job.postprocessor_hook({'status': 'finished', 'info_dict': {'filepath': str(output)}})
    snapshot = job.snapshot()
    assert snapshot['stage'] == 'finalising'
    assert [item['name'] for item in snapshot['files']] == ['clip.mp4']


def test_start_download_accepts_a_job_and_completes(client, completed_run):
    response = client.post('/api/download', json={'urls': ['https://example.com/watch?v=abc']})
    assert response.status_code == 200

    body = response.json()
    assert body['accepted'] is True
    assert body['url_count'] == 1
    job_id = body['job']['id']

    assert wait_for(lambda: jobs.get_job(job_id).status == 'completed')
    assert client.get(f'/api/jobs/{job_id}').json()['job']['status'] == 'completed'


def test_jobs_are_listed_newest_first(client, completed_run):
    first = client.post('/api/download', json={'urls': ['https://example.com/one']}).json()['job']['id']
    second = client.post('/api/download', json={'urls': ['https://example.com/two']}).json()['job']['id']

    listed = [job['id'] for job in client.get('/api/jobs').json()['jobs']]
    assert listed.index(second) < listed.index(first)


def test_missing_job_returns_404(client):
    assert client.get('/api/jobs/doesnotexist').status_code == 404
    assert client.post('/api/jobs/doesnotexist/cancel').status_code == 404


def test_cancelling_a_queued_job(client, monkeypatch):
    monkeypatch.setattr(jobs, '_run', lambda job: None)  # stays queued

    job_id = client.post('/api/download', json={'urls': ['https://example.com/one']}).json()['job']['id']
    cancelled = client.post(f'/api/jobs/{job_id}/cancel').json()['job']

    assert cancelled['status'] == 'cancelled'
    assert cancelled['stage'] == 'cancelled'
    assert cancelled['finished_at'] is not None


def test_cancelling_a_running_job(client, stuck_run):
    job_id = client.post('/api/download', json={'urls': ['https://example.com/one']}).json()['job']['id']
    assert wait_for(lambda: jobs.get_job(job_id).status == 'running')

    response = client.post(f'/api/jobs/{job_id}/cancel')
    assert response.status_code == 200
    assert response.json()['job']['stage'] == 'cancelling'

    stuck_run.set()
    assert wait_for(lambda: jobs.get_job(job_id).status == 'cancelled')


def test_deleting_a_running_job_is_rejected(client, stuck_run):
    job_id = client.post('/api/download', json={'urls': ['https://example.com/one']}).json()['job']['id']
    assert wait_for(lambda: jobs.get_job(job_id).status == 'running')

    assert client.delete(f'/api/jobs/{job_id}').status_code == 409

    stuck_run.set()


def test_deleting_a_finished_job(client, completed_run):
    job_id = client.post('/api/download', json={'urls': ['https://example.com/one']}).json()['job']['id']
    assert wait_for(lambda: jobs.get_job(job_id).status == 'completed')

    assert client.delete(f'/api/jobs/{job_id}').status_code == 200
    assert client.get(f'/api/jobs/{job_id}').status_code == 404


def test_download_rejects_non_http_urls(client, completed_run):
    response = client.post('/api/download', json={'urls': ['file:///etc/passwd']})
    assert response.status_code == 400
    assert 'http(s)' in response.json()['detail']


def test_download_validation_limits(client, completed_run):
    assert client.post('/api/download', json={'urls': []}).status_code == 422
    assert client.post('/api/download', json={'urls': ['https://x'] * 17}).status_code == 422

    too_many_options = {'urls': ['https://example.com'], 'options': {f'k{i}': i for i in range(121)}}
    assert client.post('/api/download', json=too_many_options).status_code == 400


def test_extract_audio_without_ffmpeg_is_rejected(client, monkeypatch, completed_run):
    monkeypatch.setattr('app.download.ffmpeg_info', lambda: {'available': False, 'path': None, 'version': None})

    response = client.post(
        '/api/download',
        json={'urls': ['https://example.com/one'], 'options': {'extract_audio': True}},
    )
    assert response.status_code == 400
    assert 'FFmpeg' in response.json()['detail']


def test_prune_keeps_the_newest_jobs(monkeypatch):
    with jobs._LOCK:
        jobs._JOBS.clear()
        for index in range(65):
            job = jobs.Job(id=f'job{index}', urls=['https://x'], options={})
            job.status = 'completed'
            job.finished_at = 1000 + index
            jobs._JOBS[job.id] = job

        jobs._prune()

        assert len(jobs._JOBS) == 60
        assert 'job0' not in jobs._JOBS
        assert 'job64' in jobs._JOBS


def test_delete_job_refuses_a_running_job():
    job = jobs.Job(id='running', urls=['https://x'], options={})
    job.status = 'running'
    with jobs._LOCK:
        jobs._JOBS[job.id] = job
    assert jobs.delete_job('running') is False
