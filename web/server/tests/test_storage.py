"""Tests for the download-directory helpers, including path-traversal safety."""

from __future__ import annotations

import os
import time

import pytest

from app import storage


def test_safe_join_allows_nested_paths(isolated_download_dir):
    target = storage.safe_join('a/b.mp4')
    assert target == (isolated_download_dir / 'a' / 'b.mp4').resolve()


def test_safe_join_allows_backslashes_from_windows_clients(isolated_download_dir):
    assert storage.safe_join('a\\b.mp4') == (isolated_download_dir / 'a' / 'b.mp4').resolve()


def test_safe_join_empty_returns_the_root(isolated_download_dir):
    assert storage.safe_join('') == isolated_download_dir.resolve()


@pytest.mark.parametrize('bad', ['../escape.mp4', 'a/../../escape.mp4', '..'])
def test_safe_join_rejects_parent_traversal(bad):
    with pytest.raises(ValueError, match='escapes'):
        storage.safe_join(bad)


@pytest.mark.parametrize('bad', ['/etc/passwd', 'C:/Windows/win.ini', '//server/share/x.mp4'])
def test_safe_join_rejects_absolute_paths(bad):
    with pytest.raises(ValueError, match='Absolute paths'):
        storage.safe_join(bad)


def test_safe_join_rejects_a_symlink_that_escapes(isolated_download_dir, tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    link = isolated_download_dir / 'link'
    try:
        os.symlink(outside, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks are not available to this user')

    with pytest.raises(ValueError, match='escapes'):
        storage.safe_join('link/secret.mp4')


def test_list_files_skips_hidden_and_partial_files(isolated_download_dir):
    (isolated_download_dir / 'song.mp3').write_bytes(b'a' * 10)
    (isolated_download_dir / 'clip.mp4').write_bytes(b'b' * 20)
    (isolated_download_dir / 'clip.mp4.part').write_bytes(b'c')
    (isolated_download_dir / '.hidden.mp4').write_bytes(b'd')
    hidden_dir = isolated_download_dir / '.git'
    hidden_dir.mkdir()
    (hidden_dir / 'config').write_bytes(b'e')

    files = storage.list_files()
    names = {item['name'] for item in files}

    assert names == {'song.mp3', 'clip.mp4'}
    kinds = {item['name']: item['kind'] for item in files}
    assert kinds['song.mp3'] == 'audio'
    assert kinds['clip.mp4'] == 'video'


def test_list_files_sorts_newest_first(isolated_download_dir):
    old = isolated_download_dir / 'old.mp4'
    new = isolated_download_dir / 'new.mp4'
    old.write_bytes(b'x')
    new.write_bytes(b'y')
    past = time.time() - 3600
    os.utime(old, (past, past))

    assert [item['name'] for item in storage.list_files()] == ['new.mp4', 'old.mp4']


def test_describe_file_rejects_hidden_paths(isolated_download_dir):
    hidden = isolated_download_dir / '.secret.mp4'
    hidden.write_bytes(b'x')

    with pytest.raises(ValueError, match='Hidden file'):
        storage.describe_file(hidden)


def test_files_since_filters_by_mtime_and_extension(isolated_download_dir):
    old = isolated_download_dir / 'old.mp4'
    old.write_bytes(b'x')
    past = time.time() - 3600
    os.utime(old, (past, past))
    (isolated_download_dir / 'new.mp4').write_bytes(b'y')
    (isolated_download_dir / 'new.mp3').write_bytes(b'z')

    recent = storage.files_since(time.time() - 60)
    assert {item['name'] for item in recent} == {'new.mp4', 'new.mp3'}

    audio_only = storage.files_since(time.time() - 60, extensions=['mp3'])
    assert [item['name'] for item in audio_only] == ['new.mp3']


def test_human_bytes():
    assert storage.human_bytes(None) == '0 B'
    assert storage.human_bytes(0) == '0 B'
    assert storage.human_bytes(512) == '512.0 B'
    assert storage.human_bytes(1024) == '1.0 KB'
    assert storage.human_bytes(1024 * 1024) == '1.0 MB'


def test_job_logs_are_appended_and_readable(isolated_download_dir):
    storage.append_job_log('abc123', 'first line\n')
    storage.append_job_log('abc123', 'second line\n')

    log = storage.job_log_path('abc123')
    assert log.read_text(encoding='utf-8') == 'first line\nsecond line\n'
