"""API routes to list, create/rotate, and revoke per-agent MCP Bearer tokens.

Only SHA-256 hashes are stored in ``YTDLP_MCP_KEYS_JSON`` inside
``web/server/.env`` (preserving every other line untouched). Mutations also
update ``os.environ`` immediately so changes take effect without restarting
the server.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.mcp_auth import VALID_SCOPES, hash_token

router = APIRouter()

_SERVER_DIR = Path(__file__).resolve().parents[1]
_ENV_FILE = _SERVER_DIR / '.env'
_LOCAL_TOKENS_FILE = _SERVER_DIR / 'data' / '.mcp-tokens.json'
_AGENT_RE = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9._\-]{0,63}$')


def _load_local_tokens(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(k): str(v) for k, v in parsed.items() if isinstance(k, str) and isinstance(v, str) and v}


def _save_local_tokens(path: Path, data: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def _parse_env_value(raw: str) -> str:
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _read_env_lines(env_file: Path) -> list[str]:
    if not env_file.exists():
        return []
    return env_file.read_text(encoding='utf-8').splitlines(keepends=True)


def _get_env_value(lines: list[str], key: str) -> str | None:
    pattern = re.compile(rf'^\s*{re.escape(key)}\s*=(.*)$')
    for line in lines:
        match = pattern.match(line.rstrip('\r\n'))
        if match:
            return _parse_env_value(match.group(1))
    return None


def _set_env_value(lines: list[str], key: str, value: str, *, single_quote: bool = False) -> list[str]:
    formatted = f"{key}='{value}'\n" if single_quote else f'{key}={value}\n'
    pattern = re.compile(rf'^\s*{re.escape(key)}\s*=')
    out: list[str] = []
    replaced = False
    for line in lines:
        if pattern.match(line):
            if not replaced:
                out.append(formatted)
                replaced = True
            continue
        out.append(line)
    if not replaced:
        if out and not out[-1].endswith('\n'):
            out[-1] = out[-1] + '\n'
        out.append(formatted)
    return out


def _load_entries(env_file: Path) -> tuple[list[str], list[dict[str, Any]]]:
    lines = _read_env_lines(env_file)
    raw = _get_env_value(lines, 'YTDLP_MCP_KEYS_JSON') or os.environ.get('YTDLP_MCP_KEYS_JSON') or ''
    if not raw.strip():
        return lines, []
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=500,
            detail=f'Could not parse YTDLP_MCP_KEYS_JSON: {exc}',
        ) from exc
    if not isinstance(parsed, list):
        raise HTTPException(status_code=500, detail='YTDLP_MCP_KEYS_JSON must be a JSON array.')
    return lines, [entry for entry in parsed if isinstance(entry, dict)]


def _persist_entries(env_file: Path, lines: list[str], entries: list[dict[str, Any]]) -> None:
    serialized = json.dumps(entries, separators=(',', ':'))
    next_lines = _set_env_value(lines, 'YTDLP_MCP_KEYS_JSON', serialized, single_quote=True)
    if not _get_env_value(next_lines, 'YTDLP_SIGNING_SECRET'):
        secret = os.environ.get('YTDLP_SIGNING_SECRET') or secrets.token_urlsafe(32)
        next_lines = _set_env_value(next_lines, 'YTDLP_SIGNING_SECRET', secret)
        os.environ['YTDLP_SIGNING_SECRET'] = secret
    env_file.parent.mkdir(parents=True, exist_ok=True)
    env_file.write_text(''.join(next_lines), encoding='utf-8')
    os.environ['YTDLP_MCP_KEYS_JSON'] = serialized


def _normalise_scopes(raw: list[str]) -> list[str]:
    scopes = sorted({str(item).strip().lower() for item in raw if str(item).strip()})
    if not scopes:
        raise HTTPException(status_code=400, detail='Select at least one scope (read, download, cli).')
    unknown = [scope for scope in scopes if scope not in VALID_SCOPES]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f'Unknown scope(s): {", ".join(unknown)}. Valid scopes: read, download, cli.',
        )
    return scopes


def _normalise_agent(raw: str) -> str:
    agent = raw.strip()
    if not _AGENT_RE.match(agent):
        raise HTTPException(
            status_code=400,
            detail='Agent name must be 1-64 characters using letters, numbers, dots, underscores, or hyphens.',
        )
    return agent


class CreateTokenBody(BaseModel):
    agent: str = Field(min_length=1, max_length=64)
    scopes: list[str] = Field(default_factory=lambda: ['read', 'download'])


@router.get('/mcp/tokens')
def list_mcp_tokens() -> dict[str, Any]:
    _, entries = _load_entries(_ENV_FILE)
    local_tokens = _load_local_tokens(_LOCAL_TOKENS_FILE)
    tokens = []
    for entry in entries:
        agent = str(entry.get('agent') or '')
        if not agent:
            continue
        expected_hash = str(entry.get('hash') or '').strip().lower()
        saved = local_tokens.get(agent)
        has_saved = bool(saved and hash_token(saved).lower() == expected_hash)
        tokens.append(
            {
                'agent': agent,
                'scopes': sorted(
                    {str(s).strip().lower() for s in (entry.get('scopes') or []) if str(s).strip()}
                ),
                'has_saved_token': has_saved,
            }
        )
    return {'ok': True, 'endpoint': '/api/mcp', 'tokens': tokens}


@router.get('/mcp/tokens/{agent}/secret')
def get_mcp_token_secret(agent: str) -> dict[str, Any]:
    name = _normalise_agent(agent)
    _, entries = _load_entries(_ENV_FILE)
    entry = next((item for item in entries if item.get('agent') == name), None)
    if entry is None:
        raise HTTPException(status_code=404, detail=f'Agent "{name}" was not found.')
    local_tokens = _load_local_tokens(_LOCAL_TOKENS_FILE)
    saved = local_tokens.get(name)
    expected_hash = str(entry.get('hash') or '').strip().lower()
    if not saved or hash_token(saved).lower() != expected_hash:
        raise HTTPException(
            status_code=404,
            detail=f'Only a SHA-256 hash is stored for "{name}". Rotate the token to generate a copyable one.',
        )
    return {
        'ok': True,
        'agent': name,
        'token': saved,
        'endpoint': '/api/mcp',
    }


@router.post('/mcp/tokens')
def create_or_rotate_mcp_token(body: CreateTokenBody) -> dict[str, Any]:
    agent = _normalise_agent(body.agent)
    scopes = _normalise_scopes(body.scopes)
    lines, entries = _load_entries(_ENV_FILE)

    token = 'ytdlp_' + secrets.token_urlsafe(32)
    digest = hash_token(token)
    action = 'created'
    updated: list[dict[str, Any]] = []
    for entry in entries:
        if entry.get('agent') == agent:
            action = 'rotated'
            continue
        updated.append(entry)
    updated.append({'agent': agent, 'hash': digest, 'scopes': scopes})

    _persist_entries(_ENV_FILE, lines, updated)
    local_tokens = _load_local_tokens(_LOCAL_TOKENS_FILE)
    local_tokens[agent] = token
    _save_local_tokens(_LOCAL_TOKENS_FILE, local_tokens)
    return {
        'ok': True,
        'action': action,
        'agent': agent,
        'scopes': scopes,
        'token': token,
        'endpoint': '/api/mcp',
    }


@router.delete('/mcp/tokens/{agent}')
def revoke_mcp_token(agent: str) -> dict[str, Any]:
    name = _normalise_agent(agent)
    lines, entries = _load_entries(_ENV_FILE)
    remaining = [entry for entry in entries if entry.get('agent') != name]
    if len(remaining) == len(entries):
        raise HTTPException(status_code=404, detail=f'Agent "{name}" was not found.')

    _persist_entries(_ENV_FILE, lines, remaining)
    local_tokens = _load_local_tokens(_LOCAL_TOKENS_FILE)
    if name in local_tokens:
        del local_tokens[name]
        _save_local_tokens(_LOCAL_TOKENS_FILE, local_tokens)
    return {'ok': True, 'agent': name}
