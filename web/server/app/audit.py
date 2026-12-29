"""Append-only JSONL audit log for MCP actions (never stores tokens or secrets)."""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app import storage

_LOCK = threading.Lock()


def audit_log_path() -> Path:
    raw = (os.environ.get('YTDLP_MCP_AUDIT_LOG') or '').strip()
    if raw:
        path = Path(raw).expanduser().resolve()
    else:
        path = storage.download_dir() / '.logs' / 'mcp-audit.jsonl'
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def log_event(event: str, *, agent: str, **fields: Any) -> None:
    record: dict[str, Any] = {
        'ts': round(time.time(), 3),
        'iso_time': datetime.now(timezone.utc).isoformat(),
        'event': event,
        'agent': agent,
    }
    for key, value in fields.items():
        if key.lower() in {'token', 'secret', 'password', 'authorization', 'hash'}:
            continue
        record[key] = value
    line = json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n'
    with _LOCK:
        try:
            with audit_log_path().open('a', encoding='utf-8', errors='replace') as handle:
                handle.write(line)
        except OSError:
            pass


def read_recent(limit: int = 50) -> list[dict[str, Any]]:
    path = audit_log_path()
    if not path.is_file():
        return []
    with _LOCK:
        try:
            lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
        except OSError:
            return []
    items: list[dict[str, Any]] = []
    for raw in lines[-max(1, limit):]:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            items.append(obj)
    return items
