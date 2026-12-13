import { Braces, RotateCcw, ShieldAlert } from 'lucide-react';
import { useMemo } from 'react';

import { DownloadOptionsForm } from '@/components/DownloadOptionsForm';
import { PageHeader } from '@/components/PageHeader';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Textarea } from '@/components/ui/textarea';
import { useOptions } from '@/state/options';
import { cn } from '@/lib/utils';

export function AdvancedPage() {
  const { options, setOptions, reset } = useOptions();

  const extraError = useMemo(() => {
    const raw = options.extraOptionsJson.trim();
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw) as unknown;
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        return 'Expected a JSON object, e.g. { "noplaylist": true }';
      }
      return null;
    } catch (err) {
      return err instanceof Error ? err.message : 'Invalid JSON';
    }
  }, [options.extraOptionsJson]);

  return (
    <>
      <PageHeader
        eyebrow="Power user"
        title="Advanced"
        description="Thumbnails, metadata sidecars, SponsorBlock and an allowlisted JSON escape hatch for parameters no form field covers."
        actions={
          <Button
            variant="outline"
            size="sm"
            className="gap-1.5"
            onClick={() => {
              if (window.confirm('Reset every option to its default?')) reset();
            }}
          >
            <RotateCcw className="size-3.5" />
            Reset defaults
          </Button>
        }
      />

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
        <div className="space-y-5">
          <Card className="border-white/10 bg-white/[0.025]">
            <CardHeader>
              <CardTitle className="text-base">Metadata & SponsorBlock</CardTitle>
              <CardDescription>
                Sidecar files land beside the media. Embedded thumbnails require FFmpeg and a compatible container.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <DownloadOptionsForm value={options} onChange={setOptions} sections={['meta', 'sponsor']} />
            </CardContent>
          </Card>

          <Card className="border-white/10 bg-white/[0.025]">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Braces className="size-4 text-violet-300" />
                Extra options (JSON)
              </CardTitle>
              <CardDescription>
                Merged into the request, then filtered server-side against an allowlist. Unknown or unsafe keys
                are ignored.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              <Textarea
                value={options.extraOptionsJson}
                onChange={(event) => setOptions({ ...options, extraOptionsJson: event.target.value })}
                placeholder={'{\n  "noplaylist": true,\n  "concurrent_fragment_downloads": 4\n}'}
                spellCheck={false}
                className={cn(
                  'min-h-[180px] border-white/10 bg-black/25 font-mono text-xs',
                  extraError ? 'border-red-400/40' : 'focus:border-violet-400/40',
                )}
                aria-invalid={Boolean(extraError)}
              />
              <p className={cn('text-[11px]', extraError ? 'text-red-300' : 'text-zinc-500')}>
                {extraError ?? 'Valid JSON object. Values are passed to YoutubeDL after validation.'}
              </p>
            </CardContent>
          </Card>
        </div>

        <aside className="space-y-3">
          <div className="rounded-2xl border border-amber-400/25 bg-amber-500/[0.06] p-4 text-[11px] leading-relaxed text-amber-200">
            <p className="mb-1 flex items-center gap-1.5 font-medium">
              <ShieldAlert className="size-3.5" />
              Guardrails
            </p>
            Output paths, cookie files, <span className="font-mono">exec</span>, batch files and plugin loading
            are blocked in both the form API and the CLI page. The download directory is fixed by the server.
          </div>

          <div className="rounded-2xl border border-white/[0.06] bg-white/[0.015] p-4">
            <p className="text-[11px] uppercase tracking-wider text-zinc-500">Useful keys</p>
            <ul className="mt-2 space-y-1.5 font-mono text-[10px] leading-relaxed text-zinc-400">
              <li>concurrent_fragment_downloads</li>
              <li>sleep_interval_requests</li>
              <li>max_filesize</li>
              <li>cookiesfrombrowser (blocked)</li>
              <li>trim_filenames</li>
            </ul>
          </div>
        </aside>
      </div>
    </>
  );
}
