import { AnimatePresence, motion } from 'motion/react';
import {
  ChevronRight,
  Circle,
  History,
  Loader2,
  Play,
  ShieldCheck,
  TerminalSquare,
  Trash2,
} from 'lucide-react';
import { useRef, useState } from 'react';

import { postTerminalRun, type TerminalRunResponse } from '@/api/client';
import { PageHeader } from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { cn } from '@/lib/utils';

type Entry = { line: string; at: number };

const QUICK = [
  { label: '--version', line: 'yt-dlp --version' },
  { label: '--help', line: 'yt-dlp --help' },
  { label: 'list formats', line: 'yt-dlp -F https://www.youtube.com/watch?v=jNQXAC9IVRw' },
  { label: 'simulate', line: 'yt-dlp -s https://www.youtube.com/watch?v=jNQXAC9IVRw' },
  { label: 'update check', line: 'yt-dlp --update-to stable --simulate https://www.youtube.com/watch?v=jNQXAC9IVRw' },
];

function Output({ title, text, tone }: { title: string; text: string; tone?: 'err' }) {
  return (
    <div className="space-y-1">
      <p className="text-[10px] uppercase tracking-wider text-zinc-500">{title}</p>
      <pre
        className={cn(
          'max-h-[min(380px,45dvh)] overflow-auto rounded-xl border border-white/[0.06] bg-black/35 p-3 font-mono text-[11px] leading-relaxed whitespace-pre-wrap',
          tone === 'err' ? 'text-amber-200/90' : 'text-zinc-300',
        )}
      >
        {text}
      </pre>
    </div>
  );
}

export function TerminalPage() {
  const [line, setLine] = useState('yt-dlp --version');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<TerminalRunResponse | null>(null);
  const [history, setHistory] = useState<Entry[]>([]);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  async function run(command = line) {
    const trimmed = command.trim();
    if (!trimmed) return;
    setLine(trimmed);
    setError(null);
    setResult(null);
    setLoading(true);
    try {
      const r = await postTerminalRun(trimmed);
      setResult(r);
      setHistory((current) => [{ line: trimmed, at: Date.now() }, ...current].slice(0, 12));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Sanitized shell"
        title="CLI"
        description="Run yt-dlp with strict server-side validation: no shell, no exec, no cookies or batch files, http(s) URLs only."
        actions={
          <Badge variant="outline" className="gap-1.5 border-white/10 font-normal text-zinc-400">
            <ShieldCheck className="size-3.5 text-emerald-400" />
            sandboxed
          </Badge>
        }
      />

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_280px]">
        <div className="space-y-5">
          <Card className="overflow-hidden border-white/10 bg-[#0b0b11]/80">
            <div className="flex items-center justify-between gap-2 border-b border-white/[0.06] px-4 py-2.5">
              <div className="flex items-center gap-1.5">
                <span className="size-2 rounded-full bg-red-400/70" />
                <span className="size-2 rounded-full bg-amber-400/70" />
                <span className="size-2 rounded-full bg-emerald-400/70" />
                <span className="ml-2 inline-flex items-center gap-1.5 font-mono text-[11px] text-zinc-500">
                  <TerminalSquare className="size-3" />
                  yt-dlp — {result ? `exit ${result.returncode}` : 'idle'}
                </span>
              </div>
              <span className="font-mono text-[10px] text-zinc-600">{loading ? 'running' : 'ready'}</span>
            </div>

            <div className="p-4">
              <div className="flex items-start gap-2 rounded-xl border border-white/[0.07] bg-black/35 px-3 py-2.5 transition-colors focus-within:border-violet-400/40">
                <ChevronRight className="mt-0.5 size-4 shrink-0 text-emerald-400" />
                <textarea
                  ref={inputRef}
                  value={line}
                  onChange={(e) => setLine(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      void run();
                    }
                  }}
                  rows={2}
                  spellCheck={false}
                  aria-label="yt-dlp command"
                  className="min-h-[44px] w-full resize-none bg-transparent font-mono text-xs text-zinc-200 outline-none placeholder:text-zinc-600"
                  placeholder="yt-dlp https://…"
                />
                <Button
                  size="sm"
                  className="h-8 shrink-0 gap-1.5"
                  onClick={() => void run()}
                  disabled={loading || !line.trim()}
                >
                  {loading ? <Loader2 className="size-3.5 animate-spin" /> : <Play className="size-3.5" />}
                  Run
                </Button>
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {QUICK.map((item) => (
                  <button
                    key={item.label}
                    type="button"
                    onClick={() => void run(item.line)}
                    disabled={loading}
                    className="rounded-lg border border-white/[0.07] bg-white/[0.02] px-2 py-1 font-mono text-[10px] text-zinc-400 transition-colors hover:border-white/20 hover:text-white disabled:opacity-40"
                  >
                    {item.label}
                  </button>
                ))}
              </div>

              <p className="mt-3 text-[10px] leading-relaxed text-zinc-600">
                Press <kbd className="rounded border border-white/10 px-1">Enter</kbd> to run ·{' '}
                <kbd className="rounded border border-white/10 px-1">Shift+Enter</kbd> for a new line. Output is
                capped at 400k characters and 120s.
              </p>
            </div>
          </Card>

          {error ? (
            <div className="rounded-2xl border border-red-400/25 bg-red-500/[0.06] px-4 py-3 text-sm text-red-300">
              {error}
            </div>
          ) : null}

          <AnimatePresence initial={false}>
            {result ? (
              <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <Card className="border-white/10 bg-white/[0.025]">
                  <CardHeader className="pb-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Circle
                          className={cn(
                            'size-3 fill-current',
                            result.returncode === 0 ? 'text-emerald-400' : 'text-amber-400',
                          )}
                        />
                        Result
                      </CardTitle>
                      <div className="flex items-center gap-1.5">
                        <Badge variant="outline" className="border-white/10 font-mono text-[10px] text-zinc-400">
                          exit {result.returncode}
                        </Badge>
                        {result.truncated ? (
                          <Badge variant="warning" className="font-normal">
                            truncated
                          </Badge>
                        ) : null}
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <Output title="Effective argv" text={result.argv_display.join(' \\\n  ')} />
                    {result.stdout ? <Output title="stdout" text={result.stdout} /> : null}
                    {result.stderr ? <Output title="stderr" text={result.stderr} tone="err" /> : null}
                    {!result.stdout && !result.stderr ? (
                      <p className="text-xs text-zinc-500">The command produced no output.</p>
                    ) : null}
                  </CardContent>
                </Card>
              </motion.div>
            ) : null}
          </AnimatePresence>
        </div>

        <aside className="space-y-3">
          <div className="rounded-2xl border border-white/10 bg-white/[0.025] p-4">
            <div className="flex items-center justify-between">
              <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500">
                <History className="size-3.5" /> This session
              </p>
              {history.length ? (
                <button
                  type="button"
                  onClick={() => setHistory([])}
                  className="text-zinc-600 transition-colors hover:text-zinc-300"
                  aria-label="Clear history"
                >
                  <Trash2 className="size-3" />
                </button>
              ) : null}
            </div>
            {history.length ? (
              <div className="mt-2 space-y-1">
                {history.map((entry) => (
                  <button
                    key={`${entry.at}-${entry.line}`}
                    type="button"
                    onClick={() => void run(entry.line)}
                    className="block w-full truncate rounded-lg border border-white/[0.05] bg-white/[0.02] px-2 py-1.5 text-left font-mono text-[10px] text-zinc-400 transition-colors hover:border-white/15 hover:text-zinc-200"
                    title={entry.line}
                  >
                    {entry.line}
                  </button>
                ))}
              </div>
            ) : (
              <p className="mt-2 text-[11px] text-zinc-600">Commands you run will appear here.</p>
            )}
          </div>

          <div className="rounded-2xl border border-white/[0.06] bg-white/[0.015] p-4 text-[11px] leading-relaxed text-zinc-500">
            <p className="mb-1 font-medium text-zinc-400">Blocked options</p>
            <p className="font-mono text-[10px] leading-relaxed text-zinc-500">
              --exec · --cookies · --cookies-from-browser · --load-info-json · --batch-file · --update
            </p>
            <p className="mt-2">
              This terminal is powerful: it can fetch, write files, and use CPU. Only expose it on hosts you
              trust.
            </p>
          </div>
        </aside>
      </div>
    </>
  );
}
