"""Tests for the app shell: health routes, security headers and the auth helper.

The Basic auth middleware is covered only through ``_resolve_auth`` so the
tests never enable the login gate for the rest of the suite.
"""

from __future__ import annotations

from app.main import _resolve_auth


def test_healthz_is_open(client):
    response = client.get('/healthz')

    assert response.status_code == 200
    assert response.json() == {'ok': True}


def test_api_health_reports_the_engine(client):
    body = client.get('/api/health').json()

    assert body['ok'] is True
    assert body['version']
    assert body['engine']['source'] in {'bundled', 'installed'}
    assert 'available' in body['ffmpeg']


def test_api_runtime_reports_the_download_dir(client, isolated_download_dir):
    body = client.get('/api/runtime').json()

    assert body['ok'] is True
    assert body['download_dir'] == str(isolated_download_dir.resolve())
    assert body['engine']['source'] in {'bundled', 'installed'}


def test_security_headers_are_set(client):
    headers = client.get('/healthz').headers

    assert headers['x-content-type-options'] == 'nosniff'
    assert headers['x-frame-options'] == 'SAMEORIGIN'
    assert headers['referrer-policy'] == 'strict-origin-when-cross-origin'
    assert 'camera=()' in headers['permissions-policy']


def test_unknown_api_route_is_a_404_json_error(client):
    response = client.get('/api/does-not-exist')

    assert response.status_code == 404
    assert response.json()['detail'] == 'Not found'


def test_the_spa_falls_back_to_a_json_hint_without_a_build(client, monkeypatch, tmp_path):
    monkeypatch.setattr('app.main._DIST', tmp_path / 'missing-dist')

    response = client.get('/library')

    assert response.status_code == 200
    assert 'API is running' in response.json()['message']


def test_the_spa_serves_index_html_when_a_build_exists(client, monkeypatch, tmp_path):
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html>spa</html>', encoding='utf-8')
    monkeypatch.setattr('app.main._DIST', dist)

    response = client.get('/library')

    assert response.status_code == 200
    assert 'spa' in response.text


def test_the_spa_serves_a_real_file_from_the_build(client, monkeypatch, tmp_path):
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html>spa</html>', encoding='utf-8')
    (dist / 'robots.txt').write_text('User-agent: *', encoding='utf-8')
    monkeypatch.setattr('app.main._DIST', dist)

    response = client.get('/robots.txt')

    assert response.status_code == 200
    assert response.text == 'User-agent: *'


def test_auth_is_disabled_without_configuration(monkeypatch):
    for name in ('YTDLP_AUTH', 'YTDLP_AUTH_USER', 'YTDLP_AUTH_PASS'):
        monkeypatch.delenv(name, raising=False)
    assert _resolve_auth() is None


def test_auth_reads_the_combined_variable(monkeypatch):
    monkeypatch.setenv('YTDLP_AUTH', 'humza:s3cret')
    assert _resolve_auth() == ('humza', 's3cret')


def test_auth_ignores_an_incomplete_combined_variable(monkeypatch):
    monkeypatch.setenv('YTDLP_AUTH', 'humza')
    monkeypatch.setenv('YTDLP_AUTH_USER', 'other')
    monkeypatch.setenv('YTDLP_AUTH_PASS', 'pw')
    assert _resolve_auth() == ('other', 'pw')


def test_auth_falls_back_to_the_separate_variables(monkeypatch):
    monkeypatch.delenv('YTDLP_AUTH', raising=False)
    monkeypatch.setenv('YTDLP_AUTH_USER', 'humza')
    monkeypatch.setenv('YTDLP_AUTH_PASS', 'pw')
    assert _resolve_auth() == ('humza', 'pw')


def test_auth_needs_both_separate_variables(monkeypatch):
    monkeypatch.delenv('YTDLP_AUTH', raising=False)
    monkeypatch.setenv('YTDLP_AUTH_USER', 'humza')
    monkeypatch.delenv('YTDLP_AUTH_PASS', raising=False)
    assert _resolve_auth() is None
