"""Tests for the MCP token management API routes."""

from __future__ import annotations

import json

from app import mcp_auth, mcp_tokens


def test_list_create_rotate_and_revoke_mcp_tokens(client, monkeypatch, tmp_path):
    env_file = tmp_path / '.env'
    local_tokens_file = tmp_path / '.mcp-tokens.json'
    env_file.write_text('YTDLP_AUTH=studio:pw\n', encoding='utf-8')
    monkeypatch.setattr(mcp_tokens, '_ENV_FILE', env_file)
    monkeypatch.setattr(mcp_tokens, '_LOCAL_TOKENS_FILE', local_tokens_file)
    monkeypatch.delenv('YTDLP_MCP_KEYS_JSON', raising=False)
    monkeypatch.delenv('YTDLP_SIGNING_SECRET', raising=False)

    # Initially empty
    res = client.get('/api/mcp/tokens')
    assert res.status_code == 200
    assert res.json()['tokens'] == []

    # Create a token
    created = client.post('/api/mcp/tokens', json={'agent': 'cursor', 'scopes': ['read', 'download']})
    assert created.status_code == 200
    body = created.json()
    assert body['action'] == 'created'
    assert body['agent'] == 'cursor'
    assert body['scopes'] == ['download', 'read']
    assert body['token'].startswith('ytdlp_')

    # Live-reloaded in memory immediately
    identity = mcp_auth.authenticate_bearer(f"Bearer {body['token']}")
    assert identity is not None
    assert identity.agent == 'cursor'
    assert identity.scopes == frozenset({'read', 'download'})

    # List endpoint marks has_saved_token without leaking secret on list
    listed = client.get('/api/mcp/tokens').json()
    assert listed['tokens'] == [
        {'agent': 'cursor', 'scopes': ['download', 'read'], 'has_saved_token': True}
    ]
    assert client.get('/api/mcp/tokens/cursor/secret').json()['token'] == body['token']

    # Existing .env lines are preserved (and plaintext is NOT stored in .env)
    content = env_file.read_text(encoding='utf-8')
    assert 'YTDLP_AUTH=studio:pw' in content
    assert 'YTDLP_SIGNING_SECRET=' in content
    assert body['token'] not in content

    # Rotate invalidates old token and issues a new copyable one
    rotated = client.post('/api/mcp/tokens', json={'agent': 'cursor', 'scopes': ['read']})
    assert rotated.status_code == 200
    new_token = rotated.json()['token']
    assert rotated.json()['action'] == 'rotated'
    assert mcp_auth.authenticate_bearer(f"Bearer {body['token']}") is None
    assert mcp_auth.authenticate_bearer(f'Bearer {new_token}').scopes == frozenset({'read'})
    assert client.get('/api/mcp/tokens/cursor/secret').json()['token'] == new_token

    # Revoke deletes the agent from both .env and local vault
    revoked = client.delete('/api/mcp/tokens/cursor')
    assert revoked.status_code == 200
    assert mcp_auth.authenticate_bearer(f'Bearer {new_token}') is None
    assert json.loads(env_file.read_text().split("YTDLP_MCP_KEYS_JSON='")[1].split("'")[0]) == []
    assert client.get('/api/mcp/tokens/cursor/secret').status_code == 404

    # Revoking again returns 404
    assert client.delete('/api/mcp/tokens/cursor').status_code == 404


def test_mcp_token_validation(client, monkeypatch, tmp_path):
    env_file = tmp_path / '.env'
    monkeypatch.setattr(mcp_tokens, '_ENV_FILE', env_file)
    monkeypatch.delenv('YTDLP_MCP_KEYS_JSON', raising=False)

    assert client.post('/api/mcp/tokens', json={'agent': 'bad name!', 'scopes': ['read']}).status_code == 400
    assert client.post('/api/mcp/tokens', json={'agent': 'ok', 'scopes': []}).status_code == 400
    assert client.post('/api/mcp/tokens', json={'agent': 'ok', 'scopes': ['admin']}).status_code == 400
