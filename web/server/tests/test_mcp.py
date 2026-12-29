"""Tests for the Streamable HTTP MCP server, auth, scopes, signed links, and safety limits."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

SERVER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SERVER_DIR.parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from app import audit, files, jobs, main as main_module, mcp_auth, mcp_server, preview, storage  # noqa: E402

MCP_HEADERS = {
    'Accept': 'application/json, text/event-stream',
    'Content-Type': 'application/json',
}

EXPECTED_TOOLS = {
    'get_video_info',
    'get_subtitles',
    'download',
    'get_job',
    'list_jobs',
    'cancel_job',
    'delete_job',
    'list_files',
    'get_file_link',
    'delete_file',
    'search',
    'get_runtime',
    'get_storage_status',
    'get_audit_log',
    'ytdlp_query',
}


def _make_keys_env(tokens: list[tuple[str, str, list[str]]]) -> str:
    return json.dumps(
        [
            {'agent': agent, 'hash': mcp_auth.hash_token(token), 'scopes': scopes}
            for agent, token, scopes in tokens
        ]
    )


def _rpc(client: TestClient, token: str, method: str, params: dict[str, Any] | None = None, req_id: int | None = 1):
    payload: dict[str, Any] = {'jsonrpc': '2.0', 'method': method}
    if params is not None:
        payload['params'] = params
    if req_id is not None:
        payload['id'] = req_id
    headers = {**MCP_HEADERS, 'Authorization': f'Bearer {token}'}
    return client.post('/api/mcp', headers=headers, json=payload)


def _call_tool(client: TestClient, token: str, name: str, arguments: dict[str, Any]):
    resp = _rpc(client, token, 'tools/call', {'name': name, 'arguments': arguments}, req_id=42)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert 'result' in body, body
    return body['result']


def _tool_json(result: dict[str, Any]) -> dict[str, Any]:
    assert not result.get('isError'), f'Unexpected tool error: {result}'
    if 'structuredContent' in result and isinstance(result['structuredContent'], dict):
        return result['structuredContent']
    text = result['content'][0]['text']
    return json.loads(text)


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    dl_dir = tmp_path / 'downloads'
    dl_dir.mkdir(parents=True, exist_ok=True)
    audit_file = tmp_path / 'mcp-audit.jsonl'

    rw_token = 'ytdlp_test_rw_token_1234567890'
    ro_token = 'ytdlp_test_ro_token_1234567890'
    cli_token = 'ytdlp_test_cli_token_1234567890'

    monkeypatch.setenv('YTDLP_DOWNLOAD_DIR', str(dl_dir))
    monkeypatch.setenv('YTDLP_MCP_AUDIT_LOG', str(audit_file))
    monkeypatch.setenv('YTDLP_SIGNING_SECRET', 'test-signing-secret-value')
    monkeypatch.setenv('YTDLP_PUBLIC_BASE_URL', 'https://downloader.humza.website')
    monkeypatch.setenv(
        'YTDLP_MCP_KEYS_JSON',
        _make_keys_env(
            [
                ('agent-rw', rw_token, ['read', 'download']),
                ('agent-ro', ro_token, ['read']),
                ('agent-cli', cli_token, ['read', 'download', 'cli']),
            ]
        ),
    )
    monkeypatch.setenv('YTDLP_MCP_RATE_LIMIT_PER_MIN', '60')
    monkeypatch.setenv('YTDLP_MCP_DOWNLOAD_RATE_LIMIT_PER_MIN', '10')
    monkeypatch.setenv('YTDLP_MCP_MAX_FILESIZE_MB', '500')
    monkeypatch.setenv('YTDLP_MCP_MAX_DURATION_SEC', '3600')
    monkeypatch.setenv('YTDLP_MCP_MAX_QUEUED_JOBS', '5')
    monkeypatch.setenv('YTDLP_MCP_MAX_PLAYLIST_ITEMS', '20')
    monkeypatch.setenv('YTDLP_MCP_MAX_DISK_MB', '10240')
    monkeypatch.setenv('YTDLP_MCP_RETENTION_DAYS', '7')

    monkeypatch.setattr(main_module, '_AUTH', ('studio', 'basic-test-pass'))
    mcp_auth.request_limiter.reset()
    mcp_auth.download_limiter.reset()
    jobs._JOBS.clear()

    return {
        'dl_dir': dl_dir,
        'audit_file': audit_file,
        'rw_token': rw_token,
        'ro_token': ro_token,
        'cli_token': cli_token,
        'basic_header': 'Basic ' + base64.b64encode(b'studio:basic-test-pass').decode('ascii'),
    }


def test_protocol_and_auth_separation(env):
    with TestClient(main_module.app) as client:
        # Existing Basic-auth protected endpoints remain unchanged.
        assert client.get('/healthz').status_code == 200
        assert client.get('/api/health').status_code == 401
        assert client.get('/api/health', headers={'Authorization': env['basic_header']}).status_code == 200
        assert client.get('/api/files').status_code == 401

        # /api/mcp rejects missing token, invalid token, and Basic auth (never SPA HTML).
        for hdrs in [{}, {'Authorization': 'Bearer wrong'}, {'Authorization': env['basic_header']}]:
            r_post = client.post('/api/mcp', headers={**MCP_HEADERS, **hdrs}, json={'jsonrpc': '2.0', 'id': 1, 'method': 'ping'})
            assert r_post.status_code == 401
            assert 'text/html' not in r_post.headers.get('content-type', '')
            assert r_post.headers.get('www-authenticate', '').lower().startswith('bearer')

            r_get = client.get('/api/mcp', headers=hdrs)
            assert r_get.status_code == 401
            assert 'text/html' not in r_get.headers.get('content-type', '')

        # GET and DELETE with valid Bearer return 405 Method Not Allowed, never SPA HTML.
        r_get_ok = client.get('/api/mcp', headers={'Authorization': f"Bearer {env['rw_token']}"})
        assert r_get_ok.status_code == 405
        assert 'POST' in r_get_ok.headers.get('allow', '')
        assert 'text/html' not in r_get_ok.headers.get('content-type', '')

        r_del_ok = client.delete('/api/mcp', headers={'Authorization': f"Bearer {env['rw_token']}"})
        assert r_del_ok.status_code == 405

        # Trailing slash works directly without 307 redirect.
        r_slash = client.get('/api/mcp/', headers={'Authorization': f"Bearer {env['rw_token']}"}, follow_redirects=False)
        assert r_slash.status_code == 405

        # initialize returns protocolVersion + serverInfo.
        r_init = _rpc(
            client,
            env['rw_token'],
            'initialize',
            {
                'protocolVersion': '2025-03-26',
                'capabilities': {},
                'clientInfo': {'name': 'pytest', 'version': '1.0'},
            },
            req_id=1,
        )
        assert r_init.status_code == 200
        init_body = r_init.json()
        assert init_body['result']['serverInfo']['name'] == 'ytdlp-studio'

        # Notification returns 202 Accepted.
        r_notif = _rpc(client, env['rw_token'], 'notifications/initialized', None, req_id=None)
        assert r_notif.status_code == 202

        # tools/list exposes the exact expected tools and no terminal/shell tool.
        r_list = _rpc(client, env['rw_token'], 'tools/list', {}, req_id=2)
        assert r_list.status_code == 200
        names = {tool['name'] for tool in r_list.json()['result']['tools']}
        assert names == EXPECTED_TOOLS
        assert not any('terminal' in n or 'shell' in n or 'exec' in n for n in names)


def test_read_scope_and_download_scope(env, monkeypatch: pytest.MonkeyPatch):
    sample = env['dl_dir'] / 'sample.mp3'
    sample.write_bytes(b'ID3test-audio-bytes')
    fid = storage.file_id_for_relpath('sample.mp3')

    fake_preview = {
        'ok': True,
        'kind': 'video',
        'id': 'abc123',
        'url': 'https://example.com/watch?v=abc123',
        'webpage_url': 'https://example.com/watch?v=abc123',
        'title': 'Sample Video',
        'uploader': 'Sample Channel',
        'duration': 42,
        'thumbnail': 'https://example.com/thumb.jpg',
        'live_status': 'not_live',
        'format_count': 1,
        'formats': [{'format_id': '18', 'ext': 'mp4', 'height': 360}],
    }
    monkeypatch.setattr(preview, 'extract_preview', lambda url: fake_preview)
    monkeypatch.setattr(
        mcp_server,
        '_search_youtube',
        lambda q, n: [{'id': 'abc123', 'title': 'Sample Video', 'url': 'https://example.com/v', 'channel': 'Ch', 'duration': 42, 'view_count': 10, 'thumbnail': None}],
    )

    with TestClient(main_module.app) as client:
        # Read-only agent can call all read tools.
        info = _tool_json(_call_tool(client, env['ro_token'], 'get_video_info', {'url': 'https://example.com/watch?v=abc123'}))
        assert info['title'] == 'Sample Video'
        assert info['channel'] == 'Sample Channel'
        assert info['duration'] == 42
        assert info['thumbnail'] == 'https://example.com/thumb.jpg'
        assert len(info['formats']) == 1

        srch = _tool_json(_call_tool(client, env['ro_token'], 'search', {'query': 'sample', 'limit': 3}))
        assert srch['count'] == 1
        assert srch['results'][0]['id'] == 'abc123'

        flist = _tool_json(_call_tool(client, env['ro_token'], 'list_files', {'limit': 10}))
        assert flist['count'] == 1
        assert flist['files'][0]['file_id'] == fid

        jlist = _tool_json(_call_tool(client, env['ro_token'], 'list_jobs', {'limit': 10}))
        assert jlist['count'] == 0

        link = _tool_json(_call_tool(client, env['ro_token'], 'get_file_link', {'file_id': fid}))
        assert link['url'].startswith('https://downloader.humza.website/api/files/signed/')

        # Read-only agent is denied on download and delete_file.
        dl_denied = _call_tool(client, env['ro_token'], 'download', {'url': 'https://example.com/watch?v=abc123', 'kind': 'audio', 'format': 'mp3'})
        assert dl_denied.get('isError') is True
        assert 'download' in dl_denied['content'][0]['text'].lower()

        del_denied = _call_tool(client, env['ro_token'], 'delete_file', {'file_id': fid})
        assert del_denied.get('isError') is True
        assert sample.exists()

        # Read/write agent can delete the file and audit log records it without secrets.
        deleted = _tool_json(_call_tool(client, env['rw_token'], 'delete_file', {'file_id': fid}))
        assert deleted['ok'] is True
        assert not sample.exists()

        entries = audit.read_recent(10)
        assert any(e['event'] == 'file_deleted' and e['agent'] == 'agent-rw' for e in entries)
        raw_audit = env['audit_file'].read_text(encoding='utf-8')
        assert env['rw_token'] not in raw_audit
        assert 'basic-test-pass' not in raw_audit


def test_download_tool_and_safety_caps(env, monkeypatch: pytest.MonkeyPatch):
    captured: list[dict[str, Any]] = []

    def fake_start_job(urls, options, *, agent=None, on_finished=None):
        job = jobs.Job(id='job1234567', urls=list(urls), options=dict(options), agent=agent)
        jobs._JOBS[job.id] = job
        captured.append({'urls': urls, 'options': options, 'agent': agent})
        return job

    fake_meta = {
        'ok': True,
        'kind': 'video',
        'id': 'vid1',
        'url': 'https://example.com/v1',
        'title': 'Short Clip',
        'uploader': 'Ch',
        'duration': 120,
        'thumbnail': None,
        'live_status': 'not_live',
        'formats': [],
    }
    monkeypatch.setattr(preview, 'extract_preview', lambda url: fake_meta)
    monkeypatch.setattr(jobs, 'start_job', fake_start_job)
    monkeypatch.setattr(mcp_server, 'ffmpeg_info', lambda: {'available': True, 'path': 'ffmpeg', 'version': 'mock'})

    with TestClient(main_module.app) as client:
        # Queue an audio download with trim.
        res = _tool_json(
            _call_tool(
                client,
                env['rw_token'],
                'download',
                {
                    'url': 'https://example.com/v1',
                    'kind': 'audio',
                    'quality': '128',
                    'format': 'm4a',
                    'start': '0:10',
                    'end': '0:30',
                },
            )
        )
        assert res['job_id'] == 'job1234567'
        assert res['format'] == 'm4a'
        assert res['start'] == 10.0
        assert res['end'] == 30.0
        assert captured[0]['options']['audio_codec'] == 'm4a'
        assert captured[0]['options']['extract_audio'] is True
        assert captured[0]['options']['section_start'] == 10.0
        assert captured[0]['options']['section_end'] == 30.0
        assert captured[0]['options']['extra_options']['max_filesize'] == 500 * 1024 * 1024

        # get_job & list_jobs return the queued job.
        got = _tool_json(_call_tool(client, env['ro_token'], 'get_job', {'job_id': 'job1234567'}))
        assert got['job']['job_id'] == 'job1234567'
        assert got['job']['agent'] == 'agent-rw'

        listed = _tool_json(_call_tool(client, env['ro_token'], 'list_jobs', {'limit': 5}))
        assert listed['count'] == 1

        # Reject invalid URL scheme.
        bad_url = _call_tool(client, env['rw_token'], 'download', {'url': 'file:///etc/passwd'})
        assert bad_url.get('isError') is True

        # Enforce max duration.
        monkeypatch.setenv('YTDLP_MCP_MAX_DURATION_SEC', '30')
        too_long = _call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/v1'})
        assert too_long.get('isError') is True
        assert 'duration' in too_long['content'][0]['text'].lower()
        monkeypatch.setenv('YTDLP_MCP_MAX_DURATION_SEC', '3600')

        # Enforce max queued jobs.
        monkeypatch.setenv('YTDLP_MCP_MAX_QUEUED_JOBS', '1')
        queue_full = _call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/v1'})
        assert queue_full.get('isError') is True
        assert 'queue is full' in queue_full['content'][0]['text'].lower()
        monkeypatch.setenv('YTDLP_MCP_MAX_QUEUED_JOBS', '5')

        # Enforce disk cap after retention cleanup.
        old_file = env['dl_dir'] / 'old.mp4'
        old_file.write_bytes(b'old-data')
        old_ts = time.time() - (8 * 86400)
        os.utime(old_file, (old_ts, old_ts))

        fresh_file = env['dl_dir'] / 'fresh.mp4'
        fresh_file.write_bytes(b'x' * 2048)

        monkeypatch.setenv('YTDLP_MCP_MAX_DISK_MB', '1')
        # 1 MB cap isn't exceeded by 2 KB, verify old file gets cleaned up on download!
        _tool_json(_call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/v1'}))
        assert not old_file.exists()
        assert fresh_file.exists()

        # Enforce disk cap when fresh file exceeds cap.
        fresh_big = env['dl_dir'] / 'fresh_big.mp4'
        fresh_big.write_bytes(b'x' * (1024 * 1024 + 10))
        monkeypatch.setenv('YTDLP_MCP_MAX_DISK_MB', '1')
        disk_full = _call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/v1'})
        assert disk_full.get('isError') is True
        assert 'disk usage cap' in disk_full['content'][0]['text'].lower()
        fresh_big.unlink()
        monkeypatch.setenv('YTDLP_MCP_MAX_DISK_MB', '10240')

        # Enforce download rate limit.
        mcp_auth.download_limiter.reset()
        monkeypatch.setenv('YTDLP_MCP_DOWNLOAD_RATE_LIMIT_PER_MIN', '1')
        _tool_json(_call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/v1'}))
        dl_rl = _call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/v1'})
        assert dl_rl.get('isError') is True
        assert 'rate limit' in dl_rl['content'][0]['text'].lower()

        # Audit log recorded download_queued with agent identity.
        entries = audit.read_recent(20)
        assert any(e['event'] == 'download_queued' and e['agent'] == 'agent-rw' for e in entries)


def test_ydl_opts_trim_and_public_host_header(env, monkeypatch: pytest.MonkeyPatch):
    from app.ydl_opts import build_ytdl_opts

    opts = build_ytdl_opts(
        {'format_preset': 'audio', 'extract_audio': True, 'audio_codec': 'mp3', 'section_start': 5.0, 'section_end': 15.0},
        env['dl_dir'],
        ffmpeg_available=True,
    )
    assert 'download_ranges' in opts
    assert opts['force_keyframes_at_cuts'] is True

    with TestClient(main_module.app) as client:
        r = client.post(
            '/api/mcp',
            headers={**MCP_HEADERS, 'Authorization': f"Bearer {env['ro_token']}", 'Host': 'downloader.humza.website'},
            json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list', 'params': {}},
        )
        assert r.status_code == 200
        # Also verify Accept: application/json alone works in json_response mode.
        r2 = client.post(
            '/api/mcp',
            headers={'Accept': 'application/json', 'Content-Type': 'application/json', 'Authorization': f"Bearer {env['ro_token']}"},
            json={'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}},
        )
        assert r2.status_code == 200


def test_signed_file_links(env):
    target = env['dl_dir'] / 'clip.mp4'
    target.write_bytes(b'FAKE_MP4_PAYLOAD')
    fid = storage.file_id_for_relpath('clip.mp4')

    with TestClient(main_module.app) as client:
        link = _tool_json(_call_tool(client, env['ro_token'], 'get_file_link', {'file_id': fid, 'expires_in_seconds': 300}))
        parsed = urlparse(link['url'])
        assert parsed.scheme == 'https'
        assert parsed.netloc == 'downloader.humza.website'
        qs = parse_qs(parsed.query)

        # Works WITHOUT Basic auth or Bearer token.
        ok_resp = client.get(f"{parsed.path}?{parsed.query}")
        assert ok_resp.status_code == 200
        assert ok_resp.content == b'FAKE_MP4_PAYLOAD'

        # Tampered signature rejected.
        bad_sig = client.get(f"{parsed.path}?exp={qs['exp'][0]}&sig=deadbeef")
        assert bad_sig.status_code == 403

        # Expired link rejected.
        expired_ts = int(time.time()) - 10
        expired_sig = files.sign_file_token(fid, expired_ts)
        exp_resp = client.get(f'/api/files/signed/{fid}?exp={expired_ts}&sig={expired_sig}')
        assert exp_resp.status_code == 403

        # Unknown file_id with valid signature returns 404.
        future_ts = int(time.time()) + 300
        ghost_id = '0' * 16
        ghost_sig = files.sign_file_token(ghost_id, future_ts)
        ghost_resp = client.get(f'/api/files/signed/{ghost_id}?exp={future_ts}&sig={ghost_sig}')
        assert ghost_resp.status_code == 404


def test_rate_limit(env, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv('YTDLP_MCP_RATE_LIMIT_PER_MIN', '2')
    with TestClient(main_module.app) as client:
        r1 = _rpc(client, env['ro_token'], 'tools/list', {}, req_id=1)
        r2 = _rpc(client, env['ro_token'], 'tools/list', {}, req_id=2)
        r3 = _rpc(client, env['ro_token'], 'tools/list', {}, req_id=3)
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429
        assert 'retry-after' in r3.headers


def test_manage_mcp_token_script(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    spec = importlib.util.spec_from_file_location('manage_mcp_token', REPO_ROOT / 'scripts' / 'manage-mcp-token.py')
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    env_file = tmp_path / '.env'
    env_file.write_text('YTDLP_AUTH=studio:keep-me-secret\n', encoding='utf-8')

    # Create token for alpha.
    assert mod.main(['--agent', 'alpha', '--scopes', 'read', '--env-file', str(env_file)]) == 0
    out1 = capsys.readouterr().out
    assert 'keep-me-secret' not in out1
    tok1 = [line.split(': ', 1)[1].strip() for line in out1.splitlines() if 'Token (' in line][0]
    assert tok1.startswith('ytdlp_')

    # Token is stored only as hash, never plaintext.
    env_text1 = env_file.read_text(encoding='utf-8')
    assert tok1 not in env_text1
    assert 'YTDLP_AUTH=studio:keep-me-secret' in env_text1
    assert 'YTDLP_SIGNING_SECRET=' in env_text1

    # Rotate token for alpha with cli scope too.
    assert mod.main(['--agent', 'alpha', '--scopes', 'read,download,cli', '--env-file', str(env_file)]) == 0
    out2 = capsys.readouterr().out
    tok2 = [line.split(': ', 1)[1].strip() for line in out2.splitlines() if 'Token (' in line][0]
    assert tok2 != tok1
    assert 'keep-me-secret' not in out2

    # List prints no tokens or hashes.
    assert mod.main(['--list', '--env-file', str(env_file)]) == 0
    list_out = capsys.readouterr().out
    assert 'alpha' in list_out
    assert 'cli' in list_out
    assert 'sha256:' not in list_out
    assert tok2 not in list_out

    # Revoke removes alpha.
    assert mod.main(['--agent', 'alpha', '--revoke', '--env-file', str(env_file)]) == 0
    capsys.readouterr()
    assert mod.main(['--list', '--env-file', str(env_file)]) == 0
    assert 'No MCP agents configured' in capsys.readouterr().out


def test_full_parity_tools_options_resources_prompts(env, monkeypatch: pytest.MonkeyPatch):
    captured: list[dict[str, Any]] = []

    def fake_start_job(urls, options, *, agent=None, on_finished=None):
        job = jobs.Job(id='job_parity1', urls=list(urls), options=dict(options), agent=agent)
        jobs._JOBS[job.id] = job
        jobs.save_persisted()
        captured.append({'urls': urls, 'options': options, 'agent': agent})
        return job

    def fake_preview(url: str):
        if 'playlist' in url:
            return {
                'ok': True,
                'kind': 'playlist',
                'id': 'PL1',
                'url': url,
                'title': 'Test Playlist',
                'uploader': 'Ch',
                'item_count': 25,
                'entries': [],
            }
        return {
            'ok': True,
            'kind': 'video',
            'id': 'v1',
            'url': url,
            'webpage_url': url,
            'title': 'Rich Video',
            'uploader': 'Rich Channel',
            'channel_url': 'https://example.com/ch',
            'description': 'Hello world description',
            'duration': 90,
            'view_count': 1234,
            'like_count': 56,
            'upload_date': '20261201',
            'thumbnail': 'https://example.com/t.jpg',
            'thumbnails': [],
            'live_status': 'not_live',
            'format_count': 1,
            'formats': [{'format_id': '18', 'ext': 'mp4', 'height': 360}],
            'subtitles': ['en'],
            'automatic_captions': ['en', 'es'],
        }

    monkeypatch.setattr(preview, 'extract_preview', fake_preview)
    monkeypatch.setattr(jobs, 'start_job', fake_start_job)
    monkeypatch.setattr(mcp_server, 'ffmpeg_info', lambda: {'available': True, 'path': 'ffmpeg', 'version': 'mock'})
    monkeypatch.setattr(
        mcp_server,
        '_fetch_subtitles',
        lambda url, lang='en', auto=True: {
            'ok': True,
            'title': 'Rich Video',
            'id': 'v1',
            'lang': lang,
            'filename': 'v1.en.vtt',
            'text': 'Hello world transcript line',
            'available_subtitles': ['en'],
            'available_automatic_captions': ['en'],
        },
    )

    with TestClient(main_module.app) as client:
        # Rich get_video_info fields.
        info = _tool_json(_call_tool(client, env['ro_token'], 'get_video_info', {'url': 'https://example.com/v1'}))
        assert info['description'] == 'Hello world description'
        assert info['subtitles'] == ['en']
        assert info['view_count'] == 1234

        # get_subtitles returns cleaned text.
        subs = _tool_json(_call_tool(client, env['ro_token'], 'get_subtitles', {'url': 'https://example.com/v1', 'lang': 'en'}))
        assert subs['text'] == 'Hello world transcript line'
        assert subs['truncated'] is False

        # get_runtime, get_storage_status, get_audit_log.
        rt = _tool_json(_call_tool(client, env['ro_token'], 'get_runtime', {}))
        assert rt['ok'] is True
        assert 'engine' in rt

        st = _tool_json(_call_tool(client, env['ro_token'], 'get_storage_status', {}))
        assert st['ok'] is True
        assert st['limits']['max_playlist_items'] == 20

        # Playlist rejected without allow_playlist.
        pl_no = _call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/playlist?list=PL1'})
        assert pl_no.get('isError') is True

        # Playlist exceeding max_playlist_items rejected.
        pl_big = _call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/playlist?list=PL1', 'allow_playlist': True})
        assert pl_big.get('isError') is True

        # Batch + full allowlisted options + playlist_items cap respected; max_filesize cannot be raised.
        dl = _tool_json(
            _call_tool(
                client,
                env['rw_token'],
                'download',
                {
                    'urls': ['https://example.com/playlist?list=PL1', 'https://example.com/v1'],
                    'kind': 'audio',
                    'format': 'flac',
                    'allow_playlist': True,
                    'playlist_items': '1-3',
                    'options': {
                        'writesubtitles': True,
                        'subtitleslangs': 'en.*',
                        'sponsorblock_remove': 'sponsor',
                        'embedthumbnail': True,
                        'extra_options': {'embedmetadata': True, 'max_filesize': 999999999999},
                    },
                },
            )
        )
        assert dl['job_id'] == 'job_parity1'
        opts = captured[0]['options']
        assert opts['audio_codec'] == 'flac'
        assert opts['writesubtitles'] is True
        assert opts['sponsorblock_remove'] == 'sponsor'
        assert opts['extra_options']['embedmetadata'] is True
        assert opts['extra_options']['max_filesize'] == 500 * 1024 * 1024

        # Unsupported option key rejected.
        bad_opt = _call_tool(client, env['rw_token'], 'download', {'url': 'https://example.com/v1', 'options': {'exec_cmd': 'whoami'}})
        assert bad_opt.get('isError') is True

        # cancel_job and delete_job (scope: download).
        assert _call_tool(client, env['ro_token'], 'cancel_job', {'job_id': 'job_parity1'}).get('isError') is True
        cancelled = _tool_json(_call_tool(client, env['rw_token'], 'cancel_job', {'job_id': 'job_parity1'}))
        assert cancelled['job']['status'] == 'cancelled'
        deleted = _tool_json(_call_tool(client, env['rw_token'], 'delete_job', {'job_id': 'job_parity1'}))
        assert deleted['deleted_job_id'] == 'job_parity1'

        # Audit log records events.
        aud = _tool_json(_call_tool(client, env['ro_token'], 'get_audit_log', {'limit': 20}))
        events = {e['event'] for e in aud['entries']}
        assert {'download_queued', 'job_cancelled', 'job_deleted'}.issubset(events)

        # ytdlp_query requires "cli" scope and blocks write/exec flags.
        assert _call_tool(client, env['rw_token'], 'ytdlp_query', {'args': '--version'}).get('isError') is True
        ver = _tool_json(_call_tool(client, env['cli_token'], 'ytdlp_query', {'args': '--version'}))
        assert ver['returncode'] == 0
        assert ver['stdout'].strip()
        assert _call_tool(client, env['cli_token'], 'ytdlp_query', {'args': '--exec echo https://example.com/v1'}).get('isError') is True
        assert _call_tool(client, env['cli_token'], 'ytdlp_query', {'args': '-o /tmp/x https://example.com/v1'}).get('isError') is True

        # Resources list & read.
        r_res_list = _rpc(client, env['ro_token'], 'resources/list', {}, req_id=3)
        assert r_res_list.status_code == 200
        uris = {r['uri'] for r in r_res_list.json()['result']['resources']}
        assert {'ytdlp://runtime', 'ytdlp://storage', 'ytdlp://jobs', 'ytdlp://files'}.issubset(uris)

        r_res_read = _rpc(client, env['ro_token'], 'resources/read', {'uri': 'ytdlp://storage'}, req_id=4)
        assert r_res_read.status_code == 200
        storage_doc = json.loads(r_res_read.json()['result']['contents'][0]['text'])
        assert storage_doc['ok'] is True

        # Prompts list & get.
        r_pr_list = _rpc(client, env['ro_token'], 'prompts/list', {}, req_id=5)
        assert r_pr_list.status_code == 200
        pnames = {p['name'] for p in r_pr_list.json()['result']['prompts']}
        assert {'summarize_video', 'download_clip', 'extract_audio'}.issubset(pnames)

        r_pr_get = _rpc(client, env['ro_token'], 'prompts/get', {'name': 'summarize_video', 'arguments': {'url': 'https://example.com/v1'}}, req_id=6)
        assert r_pr_get.status_code == 200
        assert 'get_subtitles' in r_pr_get.json()['result']['messages'][0]['content']['text']


def test_job_persistence_marks_interrupted_failed(env):
    running_job = jobs.Job(id='persist01', urls=['https://example.com/v1'], options={}, status='running', agent='agent-rw')
    jobs._JOBS[running_job.id] = running_job
    jobs.save_persisted()

    # Simulate restart.
    jobs._JOBS.clear()
    loaded = jobs.load_persisted()
    assert loaded == 1
    reloaded = jobs.get_job('persist01')
    assert reloaded is not None
    assert reloaded.status == 'failed'
    assert 'restart' in (reloaded.error or '').lower()


def test_clean_subtitle_text():
    sample_vtt = """WEBVTT
Kind: captions
Language: en

1
00:00:00.000 --> 00:00:02.000
<c>Hello</c> &amp; world

2
00:00:02.000 --> 00:00:04.000
Hello & world
Second line
"""
    cleaned = mcp_server._clean_subtitle_text(sample_vtt)
    assert cleaned == 'Hello & world\nSecond line'
