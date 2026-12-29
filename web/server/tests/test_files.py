"""Tests for the file library routes (list, download, delete)."""

from __future__ import annotations

import pytest


def test_lists_files_with_a_total_size(client, isolated_download_dir):
    (isolated_download_dir / 'clip.mp4').write_bytes(b'12345')
    (isolated_download_dir / 'song.mp3').write_bytes(b'123')

    body = client.get('/api/files').json()

    assert body['ok'] is True
    assert body['count'] == 2
    assert body['total_size'] == 8
    assert {item['name'] for item in body['files']} == {'clip.mp4', 'song.mp3'}


def test_downloads_a_file(client, isolated_download_dir):
    (isolated_download_dir / 'clip.mp4').write_bytes(b'hello world')

    response = client.get('/api/files/download', params={'path': 'clip.mp4'})

    assert response.status_code == 200
    assert response.content == b'hello world'
    assert 'clip.mp4' in response.headers['content-disposition']


def test_downloads_a_file_in_a_subdirectory(client, isolated_download_dir):
    nested = isolated_download_dir / 'channel'
    nested.mkdir()
    (nested / 'clip.mp4').write_bytes(b'nested')

    response = client.get('/api/files/download', params={'path': 'channel/clip.mp4'})

    assert response.status_code == 200
    assert response.content == b'nested'


def test_downloading_a_missing_file_returns_404(client):
    assert client.get('/api/files/download', params={'path': 'nope.mp4'}).status_code == 404


def test_deleting_a_file(client, isolated_download_dir):
    target = isolated_download_dir / 'clip.mp4'
    target.write_bytes(b'x')

    response = client.delete('/api/files', params={'path': 'clip.mp4'})

    assert response.status_code == 200
    assert response.json() == {'ok': True, 'deleted': 'clip.mp4'}
    assert not target.exists()


def test_deleting_a_missing_file_returns_404(client):
    assert client.delete('/api/files', params={'path': 'nope.mp4'}).status_code == 404


@pytest.mark.parametrize('bad', ['../escape.mp4', 'a/../../escape.mp4', '/etc/passwd', 'C:/Windows/win.ini'])
def test_traversal_and_absolute_paths_are_rejected(client, bad):
    response = client.get('/api/files/download', params={'path': bad})
    assert response.status_code == 400

    response = client.delete('/api/files', params={'path': bad})
    assert response.status_code == 400


def test_an_empty_path_is_rejected_by_validation(client):
    assert client.get('/api/files/download', params={'path': ''}).status_code == 422
    assert client.delete('/api/files', params={'path': ''}).status_code == 422
