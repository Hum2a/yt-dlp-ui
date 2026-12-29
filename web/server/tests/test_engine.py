"""Tests for engine selection, the download dir and runtime information."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from app import engine


@pytest.fixture
def fresh_engine(monkeypatch):
    """Reset the cached engine choice and restore the default afterwards."""
    engine.configure_engine.cache_clear()
    yield engine
    monkeypatch.delenv('YTDLP_ENGINE', raising=False)
    engine.configure_engine.cache_clear()
    engine.configure_engine()


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [
        ('2026.12.12', (2026, 12, 12)),
        ('2024.01.01-1', (2024, 1, 1, 1)),
        ('2023.07.06', (2023, 7, 6)),
        ('nightly', ()),
        ('', ()),
    ],
)
def test_version_tuple(raw, expected):
    assert engine._version_tuple(raw) == expected


def test_version_tuple_ordering_is_numeric_not_lexical():
    assert engine._version_tuple('2026.2.1') < engine._version_tuple('2026.10.1')


def test_auto_prefers_the_newer_installed_engine(fresh_engine, monkeypatch):
    monkeypatch.delenv('YTDLP_ENGINE', raising=False)
    monkeypatch.setattr(engine, '_bundled_version', lambda: '2025.01.01')
    monkeypatch.setattr(engine, '_installed_version', lambda: '2026.06.01')

    info = engine.configure_engine()

    assert info['source'] == 'installed'
    assert info['version'] == '2026.06.01'
    assert info['repo_root'] is None
    assert str(engine.REPO_ROOT) not in sys.path


def test_auto_keeps_the_bundled_engine_when_it_is_newer(fresh_engine, monkeypatch):
    monkeypatch.delenv('YTDLP_ENGINE', raising=False)
    monkeypatch.setattr(engine, '_bundled_version', lambda: '2026.12.12')
    monkeypatch.setattr(engine, '_installed_version', lambda: '2024.01.01')

    info = engine.configure_engine()

    assert info['source'] == 'bundled'
    assert info['version'] == '2026.12.12'
    assert info['repo_root'] == str(engine.REPO_ROOT)
    assert str(engine.REPO_ROOT) in sys.path


def test_auto_falls_back_to_bundled_when_only_it_exists(fresh_engine, monkeypatch):
    monkeypatch.delenv('YTDLP_ENGINE', raising=False)
    monkeypatch.setattr(engine, '_bundled_version', lambda: '2026.12.12')
    monkeypatch.setattr(engine, '_installed_version', lambda: None)

    assert engine.configure_engine()['source'] == 'bundled'


def test_auto_falls_back_to_installed_when_only_it_exists(fresh_engine, monkeypatch):
    monkeypatch.delenv('YTDLP_ENGINE', raising=False)
    monkeypatch.setattr(engine, '_bundled_version', lambda: None)
    monkeypatch.setattr(engine, '_installed_version', lambda: '2026.06.01')

    assert engine.configure_engine()['source'] == 'installed'


def test_auto_tries_the_installed_engine_when_neither_copy_is_found(fresh_engine, monkeypatch):
    monkeypatch.delenv('YTDLP_ENGINE', raising=False)
    monkeypatch.setattr(engine, '_bundled_version', lambda: None)
    monkeypatch.setattr(engine, '_installed_version', lambda: None)

    info = engine.configure_engine()

    assert info['source'] == 'installed'
    assert info['version'] is None


def test_forced_bundled_mode_ignores_a_newer_install(fresh_engine, monkeypatch):
    monkeypatch.setenv('YTDLP_ENGINE', 'BUNDLED')
    monkeypatch.setattr(engine, '_bundled_version', lambda: '2025.01.01')
    monkeypatch.setattr(engine, '_installed_version', lambda: '2026.06.01')

    info = engine.configure_engine()

    assert info['mode'] == 'bundled'
    assert info['source'] == 'bundled'
    assert str(engine.REPO_ROOT) in sys.path


def test_forced_installed_mode_ignores_an_older_install(fresh_engine, monkeypatch):
    monkeypatch.setenv('YTDLP_ENGINE', 'installed')
    monkeypatch.setattr(engine, '_bundled_version', lambda: '2026.12.12')
    monkeypatch.setattr(engine, '_installed_version', lambda: '2024.01.01')

    info = engine.configure_engine()

    assert info['source'] == 'installed'
    assert info['version'] == '2024.01.01'


def test_the_engine_choice_is_cached(fresh_engine, monkeypatch):
    monkeypatch.delenv('YTDLP_ENGINE', raising=False)
    calls = []

    def bundled():
        calls.append(1)
        return '2026.12.12'

    monkeypatch.setattr(engine, '_bundled_version', bundled)
    monkeypatch.setattr(engine, '_installed_version', lambda: None)

    first = engine.configure_engine()
    second = engine.configure_engine()

    assert first is second
    assert len(calls) == 1


def test_download_dir_uses_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv('YTDLP_DOWNLOAD_DIR', str(tmp_path / 'custom'))

    assert engine._download_dir() == (tmp_path / 'custom').resolve()


def test_download_dir_expands_a_home_prefix(monkeypatch):
    monkeypatch.setenv('YTDLP_DOWNLOAD_DIR', '~/ytdlp-tests')

    assert engine._download_dir() == (Path.home() / 'ytdlp-tests').resolve()


def test_download_dir_defaults_inside_the_server_package(monkeypatch):
    monkeypatch.delenv('YTDLP_DOWNLOAD_DIR', raising=False)

    path = engine._download_dir()

    assert path.is_absolute()
    assert path.parts[-2:] == ('data', 'downloads')


def test_runtime_info_has_the_documented_keys(client, isolated_download_dir):
    info = engine.runtime_info()

    assert set(info) == {'engine', 'ffmpeg', 'download_dir', 'platform', 'python'}
    assert info['download_dir'] == str(isolated_download_dir.resolve())
    assert info['platform'] == sys.platform
    assert info['python']


def test_ffmpeg_info_always_reports_its_shape():
    info = engine.ffmpeg_info()

    assert set(info) == {'available', 'path', 'version'}
    assert isinstance(info['available'], bool)
    if info['available']:
        assert os.path.exists(str(info['path']))
