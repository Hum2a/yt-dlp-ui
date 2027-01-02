"""Tests for the app shell: health routes, security headers and the auth helper.

The Basic auth middleware is covered only through ``_resolve_auth`` so the
tests never enable the login gate for the rest of the suite.
"""

from __future__ import annotations

from app.main import (
    _SESSION_COOKIE,
    _make_session_token,
    _resolve_auth,
    _verify_session_token,
)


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


def test_session_token_roundtrip_and_tamper_rejection():
    auth = ('humza', 's3cret')
    token = _make_session_token(auth)

    assert _verify_session_token(token, auth) is True
    assert _verify_session_token(token, ('humza', 'wrong')) is False
    assert _verify_session_token(token + 'x', auth) is False
    assert _verify_session_token(_make_session_token(auth, now=0), auth) is False
    assert _verify_session_token('not-a-token', auth) is False


def test_login_logout_flow_sets_and_clears_session_cookie(client, monkeypatch):
    monkeypatch.setattr('app.main._AUTH', ('humza', 's3cret'))

    # Unauthenticated API call returns JSON 401 WITHOUT WWW-Authenticate header
    unauth = client.get('/api/jobs')
    assert unauth.status_code == 401
    assert 'www-authenticate' not in unauth.headers
    assert unauth.json() == {'detail': 'Authentication required.'}

    # Auth status endpoint stays reachable
    status = client.get('/api/auth/status').json()
    assert status == {'ok': True, 'auth_enabled': True, 'authenticated': False, 'user': None}

    # Bad password fails cleanly with JSON 401 and no Basic alert header
    bad = client.post('/api/auth/login', json={'username': 'humza', 'password': 'wrong'})
    assert bad.status_code == 401
    assert 'www-authenticate' not in bad.headers

    # Valid login sets HttpOnly cookie and unlocks API routes
    good = client.post('/api/auth/login', json={'username': 'humza', 'password': 's3cret'})
    assert good.status_code == 200
    assert good.json() == {'ok': True, 'user': 'humza'}
    assert _SESSION_COOKIE in good.cookies

    status_after = client.get('/api/auth/status').json()
    assert status_after['authenticated'] is True
    assert status_after['user'] == 'humza'
    assert client.get('/api/jobs').status_code == 200

    # Logout clears the session
    out = client.post('/api/auth/logout')
    assert out.status_code == 200
    assert client.get('/api/jobs').status_code == 401


def test_unauthenticated_html_route_serves_spa_for_login_page(client, monkeypatch, tmp_path):
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html>login-spa</html>', encoding='utf-8')
    monkeypatch.setattr('app.main._DIST', dist)
    monkeypatch.setattr('app.main._AUTH', ('humza', 's3cret'))

    response = client.get('/jobs')

    assert response.status_code == 200
    assert 'login-spa' in response.text
    assert 'www-authenticate' not in response.headers
