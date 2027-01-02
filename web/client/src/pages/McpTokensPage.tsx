import { AnimatePresence, motion } from 'motion/react';
import {
  Check,
  Copy,
  KeyRound,
  Loader2,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  TerminalSquare,
  Trash2,
} from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';

import {
  createMcpToken,
  fetchMcpTokenSecret,
  fetchMcpTokens,
  revokeMcpToken,
  type McpTokenCreateResponse,
  type McpTokenEntry,
} from '@/api/client';
import { BorderBeam } from '@/components/bits/border-beam';
import { ShimmerButton } from '@/components/bits/shimmer-button';
import { PageHeader } from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { copyText } from '@/lib/path';
import { cn } from '@/lib/utils';

const SCOPE_META: { value: string; label: string; desc: string }[] = [
  { value: 'read', label: 'read', desc: 'List jobs, preview metadata, and read files' },
  { value: 'download', label: 'download', desc: 'Start and manage media downloads' },
  { value: 'cli', label: 'cli', desc: 'Run sanitized yt-dlp CLI commands' },
];

export function McpTokensPage() {
  const [tokens, setTokens] = useState<McpTokenEntry[]>([]);
  const [endpoint, setEndpoint] = useState('/api/mcp');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [agent, setAgent] = useState('');
  const [scopes, setScopes] = useState<string[]>(['read', 'download']);
  const [issued, setIssued] = useState<McpTokenCreateResponse | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await fetchMcpTokens();
      setTokens(data.tokens);
      setEndpoint(data.endpoint || '/api/mcp');
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load MCP tokens');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function onCopyExisting(entry: McpTokenEntry, mode: 'token' | 'json') {
    setError(null);
    try {
      const result = await fetchMcpTokenSecret(entry.agent);
      const text =
        mode === 'token'
          ? result.token
          : JSON.stringify(
              {
                mcpServers: {
                  'yt-dlp-studio': {
                    url: `${window.location.origin}${result.endpoint || endpoint}`,
                    headers: {
                      Authorization: `Bearer ${result.token}`,
                    },
                  },
                },
              },
              null,
              2,
            );
      await onCopy(`${mode}-${entry.agent}`, text);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not copy token');
    }
  }

  async function onCopy(key: string, text: string) {
    const ok = await copyText(text);
    if (!ok) return;
    setCopiedKey(key);
    window.setTimeout(() => {
      setCopiedKey((current) => (current === key ? null : current));
    }, 1800);
  }

  function toggleScope(scope: string) {
    setScopes((prev) =>
      prev.includes(scope) ? prev.filter((item) => item !== scope) : [...prev, scope].sort(),
    );
  }

  async function onCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    const name = agent.trim();
    if (!name) {
      setError('Enter an agent name (e.g. claude-code or cursor).');
      return;
    }
    if (!scopes.length) {
      setError('Select at least one scope.');
      return;
    }
    setBusy(true);
    try {
      const result = await createMcpToken({ agent: name, scopes });
      setIssued(result);
      setAgent('');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create token');
    } finally {
      setBusy(false);
    }
  }

  async function onRotate(entry: McpTokenEntry) {
    if (
      !window.confirm(
        `Rotate token for "${entry.agent}"? Its previous token will stop working immediately.`,
      )
    ) {
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const result = await createMcpToken({ agent: entry.agent, scopes: entry.scopes });
      setIssued(result);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not rotate token');
    } finally {
      setBusy(false);
    }
  }

  async function onRevoke(name: string) {
    if (!window.confirm(`Revoke MCP token for "${name}"? This takes effect immediately.`)) {
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await revokeMcpToken(name);
      if (issued?.agent === name) setIssued(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not revoke token');
    } finally {
      setBusy(false);
    }
  }

  const fullMcpUrl = `${window.location.origin}${endpoint}`;
  const snippetJson = issued
    ? JSON.stringify(
        {
          mcpServers: {
            'yt-dlp-studio': {
              url: fullMcpUrl,
              headers: {
                Authorization: `Bearer ${issued.token}`,
              },
            },
          },
        },
        null,
        2,
      )
    : '';

  return (
    <>
      <PageHeader
        eyebrow="Agent access"
        title="MCP tokens"
        description="Create, rotate, and revoke per-agent Bearer tokens for the built-in MCP endpoint. Changes apply live — no server restart needed."
        actions={
          <Button variant="outline" size="sm" className="gap-1.5" onClick={() => void load()}>
            <RefreshCw className={cn('size-3.5', loading && 'animate-spin')} />
            Refresh
          </Button>
        }
      />

      {error ? (
        <div className="mb-5 rounded-2xl border border-red-400/25 bg-red-500/[0.06] px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      ) : null}

      <AnimatePresence initial={false}>
        {issued ? (
          <motion.div
            key={`${issued.agent}-${issued.token}`}
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            className="relative mb-5 overflow-hidden rounded-2xl border border-emerald-400/30 bg-emerald-500/[0.06] p-4 md:p-5"
          >
            <BorderBeam duration={10} colorFrom="#34d399" colorTo="#22d3ee" />
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="flex items-center gap-2 text-sm font-semibold text-emerald-200">
                  <ShieldCheck className="size-4" />
                  Token {issued.action} for <span className="font-mono text-white">{issued.agent}</span>
                </p>
                <p className="mt-1 text-xs text-emerald-200/80">
                  Saved locally in gitignored <code className="font-mono">web/server/data/.mcp-tokens.json</code> so
                  you can copy it again anytime from the list below. Only its SHA-256 hash is stored in{' '}
                  <code className="font-mono">web/server/.env</code>.
                </p>
              </div>
              <Button variant="ghost" size="sm" className="h-7 text-xs text-zinc-400" onClick={() => setIssued(null)}>
                Dismiss
              </Button>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-white/10 bg-black/40 p-2.5">
              <code className="min-w-0 flex-1 break-all font-mono text-xs text-emerald-300">
                {issued.token}
              </code>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-8 gap-1.5 border-emerald-400/30 text-xs text-emerald-200"
                onClick={() => void onCopy('token', issued.token)}
              >
                {copiedKey === 'token' ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
                {copiedKey === 'token' ? 'Copied' : 'Copy token'}
              </Button>
            </div>

            <div className="mt-3">
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-[11px] font-medium text-zinc-300">MCP client config snippet</span>
                <button
                  type="button"
                  onClick={() => void onCopy('snippet', snippetJson)}
                  className="inline-flex items-center gap-1 text-[11px] text-cyan-300 hover:text-white"
                >
                  {copiedKey === 'snippet' ? <Check className="size-3" /> : <Copy className="size-3" />}
                  {copiedKey === 'snippet' ? 'Copied JSON' : 'Copy JSON'}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-xl border border-white/10 bg-black/40 p-3 font-mono text-[11px] leading-relaxed text-zinc-300">
                {snippetJson}
              </pre>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-5">
          <Card className="border-white/10 bg-white/[0.025]">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <KeyRound className="size-4 text-violet-300" />
                Configured agents ({tokens.length})
              </CardTitle>
              <CardDescription>
                Endpoint: <code className="font-mono text-zinc-300">{fullMcpUrl}</code>
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {loading && !tokens.length ? (
                <p className="text-xs text-zinc-500">Loading tokens…</p>
              ) : tokens.length ? (
                tokens.map((entry) => (
                  <div
                    key={entry.agent}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-black/20 px-3.5 py-3"
                  >
                    <div className="min-w-0">
                      <p className="font-mono text-sm font-medium text-zinc-100">{entry.agent}</p>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {entry.scopes.map((scope) => (
                          <Badge
                            key={scope}
                            variant="outline"
                            className={cn(
                              'border-white/10 px-1.5 py-0 text-[10px] font-normal',
                              scope === 'cli'
                                ? 'border-amber-400/25 bg-amber-500/10 text-amber-200'
                                : scope === 'download'
                                  ? 'border-violet-400/25 bg-violet-500/10 text-violet-200'
                                  : 'border-cyan-400/25 bg-cyan-500/10 text-cyan-200',
                            )}
                          >
                            {scope}
                          </Badge>
                        ))}
                        {!entry.has_saved_token ? (
                          <Badge
                            variant="outline"
                            className="border-white/10 bg-white/[0.03] px-1.5 py-0 text-[10px] font-normal text-zinc-500"
                            title="Only a one-way SHA-256 hash exists in .env. Rotate once to enable copying."
                          >
                            hash only — rotate to copy
                          </Badge>
                        ) : null}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {entry.has_saved_token ? (
                        <>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className={cn(
                              'h-8 gap-1.5 border-white/10 text-xs',
                              copiedKey === `token-${entry.agent}`
                                ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300'
                                : 'text-zinc-300',
                            )}
                            disabled={busy}
                            onClick={() => void onCopyExisting(entry, 'token')}
                          >
                            {copiedKey === `token-${entry.agent}` ? (
                              <Check className="size-3.5" />
                            ) : (
                              <Copy className="size-3.5" />
                            )}
                            {copiedKey === `token-${entry.agent}` ? 'Copied' : 'Copy token'}
                          </Button>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className={cn(
                              'h-8 gap-1.5 border-white/10 text-xs',
                              copiedKey === `json-${entry.agent}`
                                ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300'
                                : 'text-zinc-400',
                            )}
                            disabled={busy}
                            onClick={() => void onCopyExisting(entry, 'json')}
                          >
                            {copiedKey === `json-${entry.agent}` ? (
                              <Check className="size-3.5" />
                            ) : (
                              <Copy className="size-3.5" />
                            )}
                            {copiedKey === `json-${entry.agent}` ? 'Copied JSON' : 'JSON'}
                          </Button>
                        </>
                      ) : null}
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="h-8 gap-1.5 border-white/10 text-xs text-zinc-300"
                        disabled={busy}
                        onClick={() => void onRotate(entry)}
                      >
                        <RotateCcw className="size-3.5" />
                        Rotate
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="size-8 text-zinc-500 hover:text-red-300"
                        disabled={busy}
                        onClick={() => void onRevoke(entry.agent)}
                        aria-label={`Revoke ${entry.agent}`}
                        title={`Revoke ${entry.agent}`}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </div>
                  </div>
                ))
              ) : (
                <p className="rounded-xl border border-dashed border-white/10 px-4 py-6 text-center text-xs text-zinc-500">
                  No MCP tokens configured yet. Create one on the right to connect an agent.
                </p>
              )}
            </CardContent>
          </Card>

          <Card className="border-white/10 bg-white/[0.025]">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <TerminalSquare className="size-4 text-cyan-300" />
                CLI commands
              </CardTitle>
              <CardDescription>
                Prefer the terminal? Manage the same <code className="font-mono">YTDLP_MCP_KEYS_JSON</code>{' '}
                entry with the bundled script.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {[
                { key: 'cmd-create', label: 'Create or rotate (read + download)', cmd: 'python scripts/manage-mcp-token.py --agent claude' },
                { key: 'cmd-ro', label: 'Read-only token', cmd: 'python scripts/manage-mcp-token.py --agent observer --scopes read' },
                { key: 'cmd-list', label: 'List configured agents', cmd: 'python scripts/manage-mcp-token.py --list' },
                { key: 'cmd-revoke', label: 'Revoke an agent', cmd: 'python scripts/manage-mcp-token.py --agent observer --revoke' },
              ].map((row) => (
                <div key={row.key} className="rounded-xl border border-white/[0.07] bg-black/25 p-2.5">
                  <div className="mb-1 flex items-center justify-between text-[11px] text-zinc-500">
                    <span>{row.label}</span>
                    <button
                      type="button"
                      onClick={() => void onCopy(row.key, row.cmd)}
                      className="inline-flex items-center gap-1 text-zinc-400 hover:text-white"
                    >
                      {copiedKey === row.key ? <Check className="size-3 text-emerald-400" /> : <Copy className="size-3" />}
                      {copiedKey === row.key ? 'Copied' : 'Copy'}
                    </button>
                  </div>
                  <code className="block overflow-x-auto font-mono text-xs text-zinc-200">{row.cmd}</code>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>

        <Card className="border-white/10 bg-white/[0.025] xl:sticky xl:top-6">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Plus className="size-4 text-violet-300" />
              Create or rotate token
            </CardTitle>
            <CardDescription>
              Reusing an existing agent name rotates its token immediately.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => void onCreate(e)} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="mcp-agent-name" className="text-xs text-zinc-300">
                  Agent name
                </Label>
                <Input
                  id="mcp-agent-name"
                  value={agent}
                  onChange={(e) => setAgent(e.target.value)}
                  placeholder="e.g. claude-code, cursor"
                  className="font-mono text-xs"
                  autoComplete="off"
                />
              </div>

              <div className="space-y-2">
                <Label className="text-xs text-zinc-300">Scopes</Label>
                <div className="space-y-2">
                  {SCOPE_META.map((item) => {
                    const active = scopes.includes(item.value);
                    return (
                      <button
                        key={item.value}
                        type="button"
                        onClick={() => toggleScope(item.value)}
                        className={cn(
                          'flex w-full items-start gap-2.5 rounded-xl border px-3 py-2 text-left transition-colors',
                          active
                            ? 'border-violet-400/40 bg-violet-500/[0.10] text-white'
                            : 'border-white/[0.08] bg-black/20 text-zinc-400 hover:border-white/15',
                        )}
                      >
                        <span
                          className={cn(
                            'mt-0.5 grid size-4 shrink-0 place-items-center rounded border',
                            active
                              ? 'border-violet-400 bg-violet-500 text-white'
                              : 'border-white/20 text-transparent',
                          )}
                        >
                          <Check className="size-3" />
                        </span>
                        <span className="min-w-0">
                          <span className="block font-mono text-xs font-medium">{item.label}</span>
                          <span className="block text-[11px] text-zinc-500">{item.desc}</span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <ShimmerButton
                type="submit"
                disabled={busy}
                className="flex h-9 w-full items-center justify-center gap-2 text-xs font-medium"
              >
                {busy ? <Loader2 className="size-3.5 animate-spin" /> : <KeyRound className="size-3.5" />}
                {busy ? 'Generating…' : 'Generate token'}
              </ShimmerButton>
            </form>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
