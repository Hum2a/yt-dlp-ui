import { Gauge, Info } from 'lucide-react';
import { motion } from 'motion/react';

import { DownloadOptionsForm } from '@/components/DownloadOptionsForm';
import { PageHeader } from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useOptions } from '@/state/options';

const PRESETS = [
  { value: 'best', label: 'Best', detail: 'bv*+ba/b — highest video + audio' },
  { value: 'best_1080', label: '1080p', detail: 'height <= 1080, then merge' },
  { value: 'best_720', label: '720p', detail: 'height <= 720, then merge' },
  { value: 'best_480', label: '480p', detail: 'height <= 480, then merge' },
  { value: 'audio', label: 'Audio', detail: 'bestaudio, no video stream' },
  { value: 'custom', label: 'Custom', detail: 'your own -f expression' },
];

export function FormatsPage() {
  const { options, setOptions } = useOptions();

  return (
    <>
      <PageHeader
        eyebrow="Output control"
        title="Formats"
        description="Choose what the extractor should pick when a site exposes multiple streams. Presets translate to allowlisted yt-dlp format strings on the server."
        actions={<Badge variant="outline" className="border-white/10 font-normal text-zinc-400">auto-saved</Badge>}
      />

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_280px]">
        <Card className="border-white/10 bg-white/[0.025]">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Gauge className="size-4 text-violet-300" />
              Selection & merge
            </CardTitle>
            <CardDescription>
              The server always writes inside its own download directory. Only the fields below reach yt-dlp.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DownloadOptionsForm
              value={options}
              onChange={setOptions}
              sections={['format', 'playlist']}
            />
          </CardContent>
        </Card>

        <aside className="space-y-3">
          <div className="rounded-2xl border border-white/10 bg-white/[0.025] p-4">
            <p className="text-[11px] uppercase tracking-wider text-zinc-500">Active preset</p>
            <div className="mt-3 space-y-1.5">
              {PRESETS.map((preset) => {
                const active = options.formatPreset === preset.value;
                return (
                  <button
                    key={preset.value}
                    type="button"
                    onClick={() =>
                      setOptions({
                        ...options,
                        formatPreset: preset.value as typeof options.formatPreset,
                      })
                    }
                    className={`relative flex w-full flex-col rounded-xl border px-3 py-2 text-left transition-colors ${
                      active
                        ? 'border-violet-400/40 bg-violet-500/[0.08]'
                        : 'border-white/[0.06] bg-white/[0.02] hover:border-white/15'
                    }`}
                  >
                    {active ? (
                      <motion.span
                        layoutId="format-preset-glow"
                        className="absolute inset-0 rounded-xl ring-1 ring-violet-400/30"
                        transition={{ type: 'spring', stiffness: 350, damping: 30 }}
                      />
                    ) : null}
                    <span className="relative text-xs font-medium text-zinc-200">{preset.label}</span>
                    <span className="relative mt-0.5 font-mono text-[10px] text-zinc-500">{preset.detail}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="rounded-2xl border border-white/[0.06] bg-white/[0.015] p-4 text-[11px] leading-relaxed text-zinc-500">
            <p className="mb-1 flex items-center gap-1.5 font-medium text-zinc-400">
              <Info className="size-3.5 text-cyan-300" />
              Containers
            </p>
            MP4 merges need H.264 + AAC. If the source is VP9/AV1, pick MKV or WebM to avoid a re-encode.
          </div>
        </aside>
      </div>
    </>
  );
}
