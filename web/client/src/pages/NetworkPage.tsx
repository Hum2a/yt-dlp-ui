import { Globe2, Wifi } from 'lucide-react';

import { DownloadOptionsForm } from '@/components/DownloadOptionsForm';
import { PageHeader } from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useOptions } from '@/state/options';

export function NetworkPage() {
  const { options, setOptions } = useOptions();

  return (
    <>
      <PageHeader
        eyebrow="Connection"
        title="Network"
        description="Routing, retries and fragment concurrency. Useful behind a VPN, on flaky links, or when a segment host throttles you."
        actions={
          <Badge variant="outline" className="border-white/10 font-normal text-zinc-400">
            auto-saved
          </Badge>
        }
      />

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_280px]">
        <Card className="border-white/10 bg-white/[0.025]">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Wifi className="size-4 text-cyan-300" />
              Transport
            </CardTitle>
            <CardDescription>
              Leave a field empty to use the yt-dlp default. Numeric values are clamped by the server.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DownloadOptionsForm value={options} onChange={setOptions} sections={['net']} />
          </CardContent>
        </Card>

        <aside className="space-y-3">
          <div className="rounded-2xl border border-white/10 bg-white/[0.025] p-4 text-[11px] leading-relaxed text-zinc-500">
            <p className="mb-1 flex items-center gap-1.5 font-medium text-zinc-400">
              <Globe2 className="size-3.5 text-cyan-300" />
              Geo bypass
            </p>
            yt-dlp fakes the <span className="font-mono">X-Forwarded-For</span> header for a chosen country.
            It works only on sites that honour it — no proxy needed.
          </div>

          <div className="rounded-2xl border border-white/[0.06] bg-white/[0.015] p-4">
            <p className="text-[11px] uppercase tracking-wider text-zinc-500">Current profile</p>
            <dl className="mt-2 space-y-1.5 text-[11px]">
              <div className="flex justify-between gap-2">
                <dt className="text-zinc-500">Proxy</dt>
                <dd className="truncate font-mono text-zinc-300">{options.proxy || 'direct'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-zinc-500">Timeout</dt>
                <dd className="font-mono text-zinc-300">{options.socketTimeout || 'default'}s</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-zinc-500">Retries</dt>
                <dd className="font-mono text-zinc-300">{options.retries || 'default'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-zinc-500">Fragments</dt>
                <dd className="font-mono text-zinc-300">{options.concurrentFragments || 'default'}</dd>
              </div>
            </dl>
          </div>
        </aside>
      </div>
    </>
  );
}
