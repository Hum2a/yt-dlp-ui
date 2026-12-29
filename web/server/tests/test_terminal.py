"""Tests for the sanitized CLI terminal.

Nothing here touches the network: ``--version``/``--help`` are answered by
yt-dlp's own parser, and every test that would spawn yt-dlp replaces
``subprocess.run`` with a fake.
"""

from __future__ import annotations

import subprocess
from types import SimpleNamespace

import pytest

from app import terminal


def fake_run(monkeypatch, *, returncode=0, stdout='', stderr=''):
    calls = []

    def _run(cmd, **kwargs):
        calls.append({'cmd': cmd, 'kwargs': kwargs})
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)

    monkeypatch.setattr(terminal.subprocess, 'run', _run)
    return calls


def test_version_is_answered_without_spawning_a_process(client, monkeypatch):
    calls = fake_run(monkeypatch)

    response = client.post('/api/terminal/run', json={'line': 'yt-dlp --version'})

    assert response.status_code == 200
    body = response.json()
    assert body['returncode'] == 0
    assert body['stdout'].strip()
    assert body['truncated'] is False
    assert body['argv_display'] == ['yt-dlp', '--version']
    assert calls == []


def test_help_is_answered_without_spawning_a_process(client):
    response = client.post('/api/terminal/run', json={'line': 'yt-dlp --help'})

    assert response.status_code == 200
    assert 'Usage' in response.json()['stdout']


def test_a_plain_http_command_reaches_the_runner(client, monkeypatch):
    calls = fake_run(monkeypatch, stdout='downloaded\n')

    response = client.post(
        '/api/terminal/run',
        json={'line': 'yt-dlp -f best https://example.com/watch?v=abc'},
    )

    assert response.status_code == 200
    assert response.json()['stdout'] == 'downloaded\n'
    assert len(calls) == 1
    cmd = calls[0]['cmd']
    assert cmd[1:] == [
        '-m',
        'yt_dlp',
        '-f',
        'best',
        'https://example.com/watch?v=abc',
    ]
    # The runner must never be handed a shell string.
    assert isinstance(cmd, list)


@pytest.mark.parametrize(
    'line',
    [
        'yt-dlp https://example.com; rm -rf /',
        'yt-dlp "https://example.com/$(id)"',
        'yt-dlp "https://example.com/`id`"',
        'yt-dlp "https://example.com/a|b"',
        'yt-dlp "https://example.com/a&b"',
        'yt-dlp "https://example.com/\nfoo"',
        'yt-dlp @list.txt',
        'yt-dlp -',
    ],
)
def test_dangerous_tokens_are_rejected(client, monkeypatch, line):
    calls = fake_run(monkeypatch)

    response = client.post('/api/terminal/run', json={'line': line})

    assert response.status_code == 400
    assert calls == []


def test_too_many_arguments_are_rejected(client):
    line = 'yt-dlp ' + ' '.join(['x'] * 260)

    response = client.post('/api/terminal/run', json={'line': line})

    assert response.status_code == 400
    assert 'Too many arguments' in response.json()['detail']


def test_too_many_urls_are_rejected(client):
    line = 'yt-dlp ' + ' '.join(f'https://example.com/{i}' for i in range(33))

    response = client.post('/api/terminal/run', json={'line': line})

    assert response.status_code == 400
    assert 'Too many URLs' in response.json()['detail']


def test_a_non_http_positional_argument_is_rejected(client):
    response = client.post('/api/terminal/run', json={'line': 'yt-dlp file:///etc/passwd'})

    assert response.status_code == 400
    assert 'Only http(s) URLs' in response.json()['detail']


@pytest.mark.parametrize(
    'line',
    [
        'yt-dlp --exec "echo hi" https://example.com',
        'yt-dlp --batch-file list.txt',
        'yt-dlp --cookies-from-browser firefox',
        'yt-dlp --cookies cookies.txt https://example.com',
        'yt-dlp --load-info-json info.json',
        'yt-dlp --update-to nightly',
    ],
)
def test_high_risk_options_are_rejected(client, monkeypatch, line):
    calls = fake_run(monkeypatch)

    response = client.post('/api/terminal/run', json={'line': line})

    assert response.status_code == 400
    assert 'disabled in the web terminal' in response.json()['detail']
    assert calls == []


def test_python_without_module_name_is_rejected(client):
    response = client.post('/api/terminal/run', json={'line': 'python -c "print(1)"'})

    assert response.status_code == 400
    assert 'Command must start with' in response.json()['detail']


def test_the_python_module_prefix_is_stripped(client, monkeypatch):
    calls = fake_run(monkeypatch)

    response = client.post(
        '/api/terminal/run',
        json={'line': 'python -m yt_dlp https://example.com/watch?v=abc'},
    )

    assert response.status_code == 200
    assert response.json()['argv_display'] == ['yt-dlp', 'https://example.com/watch?v=abc']
    assert calls[0]['cmd'][1:] == ['-m', 'yt_dlp', 'https://example.com/watch?v=abc']


def test_an_unparseable_line_is_rejected(client):
    response = client.post('/api/terminal/run', json={'line': 'yt-dlp "unclosed'})

    assert response.status_code == 400
    assert 'Could not parse' in response.json()['detail']


def test_an_empty_line_is_rejected(client):
    assert client.post('/api/terminal/run', json={'line': '   '}).status_code == 400
    assert client.post('/api/terminal/run', json={'line': ''}).status_code == 422


def test_a_bad_option_is_reported_as_400(client):
    response = client.post('/api/terminal/run', json={'line': 'yt-dlp --not-a-real-option'})

    assert response.status_code == 400


def test_output_is_capped(client, monkeypatch):
    fake_run(monkeypatch, stdout='x' * 300_000, stderr='y' * 300_000)

    response = client.post('/api/terminal/run', json={'line': 'yt-dlp https://example.com/one'})

    body = response.json()
    assert body['truncated'] is True
    assert 'stdout truncated' in body['stdout']
    assert 'stderr truncated' in body['stderr']
    assert len(body['stdout']) < 210_000
    assert len(body['stderr']) < 210_000


def test_output_at_the_cap_is_not_truncated(client, monkeypatch):
    fake_run(monkeypatch, stdout='x' * 1000)

    body = client.post('/api/terminal/run', json={'line': 'yt-dlp https://example.com/one'}).json()

    assert body['truncated'] is False
    assert body['stdout'] == 'x' * 1000


def test_a_timeout_returns_504(client, monkeypatch):
    def _timeout(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, terminal._TIMEOUT_SEC)

    monkeypatch.setattr(terminal.subprocess, 'run', _timeout)

    response = client.post('/api/terminal/run', json={'line': 'yt-dlp https://example.com/one'})

    assert response.status_code == 504
    assert 'timeout' in response.json()['detail']
