#!/usr/bin/env python3
"""Create, rotate, list, or revoke per-agent MCP Bearer tokens.

Stores only SHA-256 hashes in ``YTDLP_MCP_KEYS_JSON`` inside ``web/server/.env``
(preserving every other line untouched and never printing existing secrets).

Examples:
    # Create or rotate a token with default scopes (read,download)
    python scripts/manage-mcp-token.py --agent claude

    # Create a read-only token
    python scripts/manage-mcp-token.py --agent observer --scopes read

    # List configured agents and scopes (no tokens or hashes shown)
    python scripts/manage-mcp-token.py --list

    # Revoke an agent's token
    python scripts/manage-mcp-token.py --agent observer --revoke
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path

VALID_SCOPES = {'read', 'download', 'cli'}
DEFAULT_ENV_FILE = Path(__file__).resolve().parents[1] / 'web' / 'server' / '.env'


def hash_token(token: str) -> str:
    return 'sha256:' + hashlib.sha256(token.encode('utf-8')).hexdigest()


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


def _load_entries(lines: list[str]) -> list[dict]:
    raw = _get_env_value(lines, 'YTDLP_MCP_KEYS_JSON')
    if not raw:
        return []
    parsed = json.loads(raw)
    if not isinstance(parsed, list):
        raise ValueError('YTDLP_MCP_KEYS_JSON must be a JSON array.')
    return [entry for entry in parsed if isinstance(entry, dict)]


def _save_env_lines(env_file: Path, lines: list[str]) -> None:
    env_file.parent.mkdir(parents=True, exist_ok=True)
    env_file.write_text(''.join(lines), encoding='utf-8')


def _parse_scopes(raw: str) -> list[str]:
    scopes = [part.strip().lower() for part in raw.split(',') if part.strip()]
    if not scopes:
        raise ValueError('At least one scope is required (read, download, cli).')
    unknown = [s for s in scopes if s not in VALID_SCOPES]
    if unknown:
        raise ValueError(f'Unknown scope(s): {", ".join(unknown)}. Valid: read, download, cli.')
    # Deterministic order, unique.
    return sorted(set(scopes))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Create, rotate, list, or revoke MCP agent tokens.')
    parser.add_argument('--agent', help='Agent identifier (e.g. claude, codex, home-assistant).')
    parser.add_argument(
        '--scopes',
        default='read,download',
        help='Comma-separated scopes (default: read,download). Valid: read, download, cli.',
    )
    parser.add_argument('--list', action='store_true', help='List agent names and scopes (no secrets).')
    parser.add_argument('--revoke', action='store_true', help='Revoke the specified agent token.')
    parser.add_argument(
        '--env-file',
        type=Path,
        default=DEFAULT_ENV_FILE,
        help=f'Path to .env file (default: {DEFAULT_ENV_FILE}).',
    )
    args = parser.parse_args(argv)

    env_file: Path = args.env_file
    lines = _read_env_lines(env_file)
    try:
        entries = _load_entries(lines)
    except (json.JSONDecodeError, ValueError) as exc:
        print(f'ERROR: Could not parse YTDLP_MCP_KEYS_JSON in {env_file}: {exc}', file=sys.stderr)
        return 1

    if args.list:
        if not entries:
            print('No MCP agents configured.')
            return 0
        for entry in entries:
            name = entry.get('agent', '?')
            scopes = ','.join(entry.get('scopes') or [])
            print(f'{name}\tscopes={scopes}')
        return 0

    if not args.agent or not args.agent.strip():
        parser.error('--agent is required unless --list is used.')
    agent = args.agent.strip()

    if args.revoke:
        remaining = [e for e in entries if e.get('agent') != agent]
        if len(remaining) == len(entries):
            print(f'Agent "{agent}" was not found.', file=sys.stderr)
            return 1
        lines = _set_env_value(lines, 'YTDLP_MCP_KEYS_JSON', json.dumps(remaining, separators=(',', ':')), single_quote=True)
        _save_env_lines(env_file, lines)
        print(f'Revoked MCP token for "{agent}". Restart the server to apply.')
        return 0

    try:
        scopes = _parse_scopes(args.scopes)
    except ValueError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1

    token = 'ytdlp_' + secrets.token_urlsafe(32)
    digest = hash_token(token)
    action = 'Created'
    updated: list[dict] = []
    for entry in entries:
        if entry.get('agent') == agent:
            action = 'Rotated'
            continue
        updated.append(entry)
    updated.append({'agent': agent, 'hash': digest, 'scopes': scopes})

    lines = _set_env_value(
        lines,
        'YTDLP_MCP_KEYS_JSON',
        json.dumps(updated, separators=(',', ':')),
        single_quote=True,
    )
    if not _get_env_value(lines, 'YTDLP_SIGNING_SECRET'):
        lines = _set_env_value(lines, 'YTDLP_SIGNING_SECRET', secrets.token_urlsafe(32))
    _save_env_lines(env_file, lines)

    print(f'{action} MCP token for agent "{agent}" (scopes: {", ".join(scopes)}).')
    print(f'Token (shown once — copy it now): {token}')
    print(f'Updated {env_file}. Restart the server to apply.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
