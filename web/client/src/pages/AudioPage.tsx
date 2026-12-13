import { Music2, Waves } from 'lucide-react';

import { DownloadOptionsForm } from '@/components/DownloadOptionsForm';
import { PageHeader } from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useRuntime } from '@/hooks/useRuntime';
import { useOptions } from '@/state/options';

const CODECS = [
  { value: 'mp3', label: 'MP3', hint: 'universal, lossy' },
  { value: 'm4a', label: 'M4A', hint: 'AAC, Apple-friendly' },
  { value: 'opus', label: 'Opus', hint: 'best size/quality' },
  { value: 'flac', label: 'FLAC', hint: 'lossless, large' },
  { value: 'wav', label: 'WAV', hint: 'uncompressed' },
];

export function AudioPage() {
  const { options, setOptions } = useOptions();
  const runtime = useRuntime();
  const ffmpegReady = runtime?.ffmpeg.available ?? true;

  return (
    <>
      <PageHeader
        eyebrow="Post-processing"
        title="Audio"
        description="Extract the audio track after download and (optionally) remux it into a portable codec with FFmpeg."
        actions={
          <Badge
            variant={ffmpegReady ? 'success' : 'warning'}
            className="gap-1.5 font-normal"
          >
            <span className="size-1.5 rounded-full bg-current" />
            FFmpeg {ffmpegReady ? 'ready' : 'missing'}
          </Badge>
        }
      />

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_280px]">
        <Card className="border-white/10 bg-white/[0.025]">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Waves className="size-4 text-cyan-300" />
              Extraction pipeline
            </CardTitle>
            <CardDescription>
              Audio-only downloads skip video entirely. Extraction re-encodes only when the target codec
              differs from the source.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DownloadOptionsForm value={options} onChange={setOptions} sections={['audio']} />
          </CardContent>
        </Card>

        <aside className="space-y-3">
          <div className="rounded-2xl border border-white/10 bg-white/[0.025] p-4">
            <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500">
              <Music2 className="size-3.5" /> Quick codec
            </p>
            <div className="mt-3 grid grid-cols-2 gap-1.5">
              {CODECS.map((codec) => {
                const active = options.extractAudio && options.audioCodec === codec.value;
                return (
                  <button
                    key={codec.value}
                    type="button"
                    onClick={() =>
                      setOptions({ ...options, extractAudio: true, audioCodec: codec.value })
                    }
                    className={`rounded-xl border px-2.5 py-2 text-left transition-colors ${
                      active
                        ? 'border-cyan-400/40 bg-cyan-500/[0.08]'
                        : 'border-white/[0.06] bg-white/[0.02] hover:border-white/15'
                    }`}
                  >
                    <span className="block text-xs font-medium text-zinc-200">{codec.label}</span>
                    <span className="mt-0.5 block text-[10px] text-zinc-500">{codec.hint}</span>
                  </button>
                );
              })}
            </div>
            <Button
              variant="outline"
              size="sm"
              className="mt-3 w-full"
              onClick={() => setOptions({ ...options, formatPreset: 'audio', extractAudio: false })}
            >
              Native audio only (fastest)
            </Button>
            <p className="mt-2 text-[10px] leading-relaxed text-zinc-500">
              Keeps the source codec (often Opus or AAC) and avoids a full re-encode — ideal for playlists.
            </p>
          </div>

          {!ffmpegReady ? (
            <div className="rounded-2xl border border-amber-400/25 bg-amber-500/[0.06] p-3 text-[11px] leading-relaxed text-amber-200">
              FFmpeg was not detected. Extraction and stream merging will fall back to progressive formats.
            </div>
          ) : null}
        </aside>
      </div>
    </>
  );
}
