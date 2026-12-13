import { Captions, Languages } from 'lucide-react';

import { DownloadOptionsForm } from '@/components/DownloadOptionsForm';
import { PageHeader } from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useOptions } from '@/state/options';

const LANGS = [
  { value: 'en.*', label: 'English' },
  { value: 'en.*,ja', label: 'English + Japanese' },
  { value: 'all', label: 'Everything available' },
];

export function SubtitlesPage() {
  const { options, setOptions } = useOptions();

  return (
    <>
      <PageHeader
        eyebrow="Captions"
        title="Subtitles"
        description="Fetch human or auto-generated captions, keep them as sidecar files, or embed them into the video container."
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
              <Captions className="size-4 text-violet-300" />
              Caption tracks
            </CardTitle>
            <CardDescription>
              Embedding needs FFmpeg and a container that supports subtitle streams (MP4 or MKV).
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DownloadOptionsForm value={options} onChange={setOptions} sections={['subs']} />
          </CardContent>
        </Card>

        <aside className="space-y-3">
          <div className="rounded-2xl border border-white/10 bg-white/[0.025] p-4">
            <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500">
              <Languages className="size-3.5" /> Language presets
            </p>
            <div className="mt-3 space-y-1.5">
              {LANGS.map((lang) => {
                const active = options.subtitleslangs === lang.value;
                return (
                  <button
                    key={lang.value}
                    type="button"
                    onClick={() =>
                      setOptions({
                        ...options,
                        subtitleslangs: lang.value,
                        writesubtitles: true,
                      })
                    }
                    className={`w-full rounded-xl border px-3 py-2 text-left transition-colors ${
                      active
                        ? 'border-violet-400/40 bg-violet-500/[0.08]'
                        : 'border-white/[0.06] bg-white/[0.02] hover:border-white/15'
                    }`}
                  >
                    <span className="block text-xs font-medium text-zinc-200">{lang.label}</span>
                    <span className="mt-0.5 block font-mono text-[10px] text-zinc-500">{lang.value}</span>
                  </button>
                );
              })}
            </div>
            <Button
              variant="outline"
              size="sm"
              className="mt-3 w-full"
              onClick={() =>
                setOptions({ ...options, writesubtitles: false, writeautomaticsub: false, embedsubtitles: false })
              }
            >
              Don't fetch subtitles
            </Button>
          </div>

          <div className="rounded-2xl border border-white/[0.06] bg-white/[0.015] p-4 text-[11px] leading-relaxed text-zinc-500">
            Auto-captions are machine-generated and often inaccurate. Prefer manual tracks when the uploader
            provides them.
          </div>
        </aside>
      </div>
    </>
  );
}
