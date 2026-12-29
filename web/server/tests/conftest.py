"""Shared pytest setup for the yt-dlp web server.

Every test runs against a throwaway download directory and never inherits the
host's real HTTP Basic credentials, so nothing here touches real downloads or
the production login gate.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

# The repository's own pytest run (``devscripts/run_tests.py``) collects every
# test file in the tree without installing the web app's dependencies. Skip
# this directory there instead of failing collection with ModuleNotFoundError.
_WEB_DEPS = ('fastapi', 'dotenv', 'httpx')
collect_ignore_glob = [] if all(importlib.util.find_spec(name) for name in _WEB_DEPS) else ['*.py']

# Import-time settings in app.main read these once, so clear them first.
for _name in ('YTDLP_AUTH', 'YTDLP_AUTH_USER', 'YTDLP_AUTH_PASS'):
    os.environ.pop(_name, None)


@pytest.fixture(autouse=True)
def isolated_download_dir(tmp_path, monkeypatch):
    target = tmp_path / 'downloads'
    target.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv('YTDLP_DOWNLOAD_DIR', str(target))
    return target


@pytest.fixture(autouse=True)
def clean_jobs():
    from app import jobs

    with jobs._LOCK:
        jobs._JOBS.clear()
    yield
    with jobs._LOCK:
        jobs._JOBS.clear()


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main as main_module

    monkeypatch.setattr(main_module, '_AUTH', None)
    with TestClient(main_module.app) as test_client:
        yield test_client
