"""Per-agent Bearer token authentication, scopes, and rate limiting for MCP."""

from __future__ import annotations

import contextvars
import hashlib
import hmac
import json
import logging
import math
import os
import threading
import time
from collections import deque
from dataclasses import dataclass

logger = logging.getLogger(__name__)

VALID_SCOPES = frozenset({'read', 'download', 'cli'})


@dataclass(frozen=True)
class AgentIdentity:
    agent: str
    scopes: frozenset[str]

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes


current_agent: contextvars.ContextVar[AgentIdentity | None] = contextvars.ContextVar(
    'ytdlp_mcp_current_agent',
    default=None,
)


def hash_token(token: str) -> str:
    """Return lowercase SHA-256 hex digest with ``sha256:`` prefix."""
    digest = hashlib.sha256(token.encode('utf-8')).hexdigest()
    return f'sha256:{digest}'


def _normalise_hash(raw: str) -> str | None:
    text = (raw or '').strip().lower()
    if text.startswith('sha256:'):
        text = text[7:].strip()
    if len(text) != 64:
        return None
    if any(ch not in '0123456789abcdef' for ch in text):
        return None
    return text


def load_keys() -> list[tuple[AgentIdentity, str]]:
    """Parse ``YTDLP_MCP_KEYS_JSON`` into ``(AgentIdentity, sha256_hex)`` pairs."""
    raw = (os.environ.get('YTDLP_MCP_KEYS_JSON') or '').strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning('YTDLP_MCP_KEYS_JSON is not valid JSON; denying all MCP tokens.')
        return []
    if not isinstance(parsed, list):
        logger.warning('YTDLP_MCP_KEYS_JSON must be a JSON array; denying all MCP tokens.')
        return []

    out: list[tuple[AgentIdentity, str]] = []
    for entry in parsed:
        if not isinstance(entry, dict):
            continue
        agent = str(entry.get('agent') or '').strip()
        digest = _normalise_hash(str(entry.get('hash') or ''))
        raw_scopes = entry.get('scopes')
        if not agent or not digest:
            continue
        if isinstance(raw_scopes, list):
            scopes = frozenset(str(s).strip().lower() for s in raw_scopes if str(s).strip())
        elif isinstance(raw_scopes, str):
            scopes = frozenset(p.strip().lower() for p in raw_scopes.split(',') if p.strip())
        else:
            scopes = frozenset()
        out.append((AgentIdentity(agent=agent, scopes=scopes), digest))
    return out


def authenticate_bearer(auth_header: str | None) -> AgentIdentity | None:
    """Validate an ``Authorization: Bearer <token>`` header against stored hashes."""
    if not auth_header:
        return None
    prefix = auth_header[:7].lower()
    if prefix != 'bearer ':
        return None
    token = auth_header[7:].strip()
    if not token:
        return None

    candidate = hashlib.sha256(token.encode('utf-8')).hexdigest()
    matched: AgentIdentity | None = None
    # Scan every key to avoid leaking which entry matched via early exit.
    for identity, expected_hex in load_keys():
        if hmac.compare_digest(candidate, expected_hex):
            matched = identity
    return matched


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter (requests per 60 seconds)."""

    def __init__(self, *, window_seconds: float = 60.0) -> None:
        self._window = window_seconds
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}

    def check(self, key: str, limit: int) -> tuple[bool, int]:
        """Consume one slot if under ``limit``. Returns ``(allowed, retry_after_sec)``."""
        if limit <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            bucket = self._events.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(self._window - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


request_limiter = SlidingWindowRateLimiter(window_seconds=60.0)
download_limiter = SlidingWindowRateLimiter(window_seconds=60.0)
