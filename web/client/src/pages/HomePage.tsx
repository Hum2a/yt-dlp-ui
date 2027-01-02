import { motion } from 'motion/react';
import {
  Activity,
  ArrowRight,
  Check,
  ClipboardPaste,
  Cpu,
  FolderOpen,
  Info,
  Link2,
  ListChecks,
  ListVideo,
  Loader2,
  Play,
  RotateCcw,
  ShieldCheck,
  TerminalSquare,
  X,
  Zap,
} from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

import {
  postDownload,
  postPreview,
  type DownloadStartResponse,
  type PlaylistPreview,
  type PreviewItem,
} from '@/api/client';
import { BorderBeam } from '@/components/bits/border-beam';
import { DownloadIcon, SparkleIcon } from '@/components/bits/animated-icons';
import { GooeyTabs } from '@/components/bits/gooey-tabs';
import { ShimmerButton } from '@/components/bits/shimmer-button';
import { SpotlightCard } from '@/components/bits/spotlight-card';
import { DownloadOptionsForm } from '@/components/DownloadOptionsForm';
import { PageHeader } from '@/components/PageHeader';
import { PreviewResults } from '@/components/PreviewResults';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Textarea } from '@/components/ui/textarea';
import { useJobs } from '@/hooks/useJobs';
import { useRuntime } from '@/hooks/useRuntime';
import { downloadOptionsToApiPayload } from '@/lib/downloadOptions';
import { findPlaylistLinks, formatPlaylistItems } from '@/lib/playlist';
import { useOptions } from '@/state/options';
import { cn } from '@/lib/utils';

type Mode = 'video' | 'audio' | 'custom';
type PlaylistMode = 'single' | 'select' | 'all';

const MODE_ITEMS = [
  { value: 'video' as const, label: 'Video' },
  { value: 'audio' as const, label: 'Audio' },
  { value: 'custom' as const, label: 'Custom' },
];

function parseUrls(raw: string): string[] {
  return Array.from(
    new Set(
      raw
        .split(/[\s\n]+/)
        .map((part) => part.trim())
        .filter((part) => /^https?:\/\//i.test(part)),
    ),
  );
}

function EngineCard() {
  const runtime = useRuntime();

  return (
    <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.025] p-4">
      <div className="flex items-center justify-between">
        <p className="flex items-center gap-2 text-xs font-medium text-zinc-300">
          <Cpu className="size-3.5 text-violet-300" />
          Engine
        </p>
        <Badge variant="outline" className="border-white/10 font-normal text-zinc-400">
          {runtime?.engine.source ?? '…'}
        </Badge>
      </div>
      {runtime ? (
        <div className="mt-3 space-y-2 text-xs">
          <Row label="yt-dlp" value={runtime.engine.version ?? 'unknown'} mono />
          <Row
            label="FFmpeg"
            value={runtime.ffmpeg.available ? 'ready' : 'missing'}
            tone={runtime.ffmpeg.available ? 'good' : 'warn'}
          />
          <div className="pt-1">
            <p className="text-[10px] uppercase tracking-wider text-zinc-500">Output</p>
            <p className="mt-1 truncate font-mono text-[11px] text-zinc-400" title={runtime.download_dir}>
              {runtime.download_dir}
            </p>
          </div>
        </div>
      ) : (
        <p className="mt-3 text-xs text-zinc-500">Connecting to the local API…</p>
      )}
    </div>
  );
}

function Row({
  label,
  value,
  mono,
  tone,
}: {
  label: string;
  value: string;
  mono?: boolean;
  tone?: 'good' | 'warn';
}) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="text-zinc-500">{label}</span>
      <span
        className={cn(
          mono && 'font-mono',
          tone === 'good' && 'text-emerald-400',
          tone === 'warn' && 'text-amber-400',
          !tone && 'text-zinc-300',
        )}
      >
        {value}
      </span>
    </div>
  );
}

function ActiveJobsCard() {
  const { jobs } = useJobs(2500);
  const active = jobs.filter((job) => job.status === 'running' || job.status === 'queued').slice(0, 3);
  const done = jobs.filter((job) => job.status === 'completed').length;

  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.025] p-4">
      <div className="flex items-center justify-between">
        <p className="flex items-center gap-2 text-xs font-medium text-zinc-300">
          <Activity className="size-3.5 text-cyan-300" />
          Live queue
        </p>
        <Link to="/jobs" className="text-[11px] text-zinc-500 transition-colors hover:text-white">
          All jobs
        </Link>
      </div>
      {active.length ? (
        <div className="mt-3 space-y-3">
          {active.map((job) => (
            <div key={job.id} className="space-y-1.5">
              <div className="flex items-center justify-between gap-2 text-[11px]">
                <span className="truncate text-zinc-300">
                  {job.current_title ?? job.title ?? job.urls[0]}
                </span>
                <span className="font-mono text-zinc-500">{job.percent.toFixed(0)}%</span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.06]">
                <motion.div
                  className="h-full rounded-full bg-gradient-to-r from-violet-500 to-cyan-400"
                  animate={{ width: `${Math.max(job.percent, 2)}%` }}
                  transition={{ type: 'spring', stiffness: 120, damping: 24 }}
                />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="mt-3 text-xs text-zinc-500">
          Nothing downloading. {done ? `${done} finished in this session.` : 'Queue is clear.'}
        </p>
      )}
      <div className="mt-3 flex items-center gap-3 border-t border-white/[0.06] pt-3 text-[11px] text-zinc-500">
        <span className="inline-flex items-center gap-1.5">
          <span className="size-1.5 rounded-full bg-emerald-400 animate-pulse-dot" />
          local worker
        </span>
        <span className="inline-flex items-center gap-1.5">
          <ShieldCheck className="size-3" />
          no upload
        </span>
      </div>
    </div>
  );
}

export function HomePage() {
  const { options, setOptions, reset } = useOptions();
  const runtime = useRuntime();
  const navigate = useNavigate();
  const [urls, setUrls] = useState('');
  const [preview, setPreview] = useState<PreviewItem[] | null>(null);
  const [previewedFor, setPreviewedFor] = useState('');
  const [previewLoading, setPreviewLoading] = useState(false);
  const [downloadLoading, setDownloadLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [started, setStarted] = useState<DownloadStartResponse | null>(null);
  const [playlistMode, setPlaylistMode] = useState<PlaylistMode | null>(null);
  const [selectedByUrl, setSelectedByUrl] = useState<Record<string, number[]>>({});

  const list = useMemo(() => parseUrls(urls), [urls]);
  const listKey = list.join('\n');
  const stale = preview !== null && previewedFor !== listKey;

  const detectedPlaylists = useMemo(() => findPlaylistLinks(list), [list]);
  const highlightedVideoIdByUrl = useMemo(() => {
    const map: Record<string, string | null> = {};
    for (const info of detectedPlaylists) {
      map[info.url] = info.videoId;
    }
    return map;
  }, [detectedPlaylists]);
  const freshPreview = stale ? null : preview;
  const previewPlaylists = useMemo(
    () =>
      (freshPreview ?? []).filter(
        (item): item is PlaylistPreview => item.ok && item.kind === 'playlist',
      ),
    [freshPreview],
  );
  const primaryPlaylistInfo = detectedPlaylists[0] ?? null;
  const hasPlaylist = detectedPlaylists.length > 0 || previewPlaylists.length > 0;
  const canDownloadSingle = Boolean(primaryPlaylistInfo?.hasVideoId);

  const effectivePlaylistMode: PlaylistMode = useMemo(() => {
    if (!hasPlaylist) return 'all';
    if (playlistMode === 'single' && !canDownloadSingle) return 'all';
    if (playlistMode) return playlistMode;
    return canDownloadSingle ? 'single' : 'all';
  }, [hasPlaylist, playlistMode, canDownloadSingle]);

  const activePreviewPlaylist = previewPlaylists[0] ?? null;
  const activeSelectedIndices = activePreviewPlaylist
    ? selectedByUrl[activePreviewPlaylist.url] ?? []
    : [];
  const activePlaylistRange = formatPlaylistItems(activeSelectedIndices);

  const downloadLabel = useMemo(() => {
    if (downloadLoading) return 'Starting…';
    if (!hasPlaylist) return 'Download';
    if (effectivePlaylistMode === 'single') return 'Download video';
    if (effectivePlaylistMode === 'select') {
      return activeSelectedIndices.length
        ? `Download ${activeSelectedIndices.length} selected`
        : 'Download selected';
    }
    return 'Download playlist';
  }, [downloadLoading, hasPlaylist, effectivePlaylistMode, activeSelectedIndices.length]);

  const mode: Mode =
    options.formatPreset === 'audio' ? 'audio' : options.formatPreset === 'custom' ? 'custom' : 'video';

  function setMode(next: Mode) {
    setOptions({
      ...options,
      formatPreset: next === 'audio' ? 'audio' : next === 'custom' ? 'custom' : 'best',
    });
  }

  function handleUrlsChange(next: string) {
    const nextKey = parseUrls(next).join('\n');
    if (nextKey !== listKey) {
      setPlaylistMode(null);
      setSelectedByUrl({});
      setError(null);
    }
    setUrls(next);
  }

  function handlePlaylistSelectionChange(url: string, indices: number[]) {
    setSelectedByUrl((prev) => ({ ...prev, [url]: indices }));
    setPlaylistMode('select');
    setError(null);
  }

  async function onPaste() {
    try {
      const text = await navigator.clipboard.readText();
      if (text.trim()) {
        const next = urls.trim() ? `${urls.trim()}\n${text.trim()}` : text.trim();
        handleUrlsChange(next);
      }
    } catch {
      setError('Clipboard access was blocked. Paste with Ctrl+V instead.');
    }
  }

  async function onPreview(): Promise<PreviewItem[] | null> {
    setError(null);
    if (!list.length) {
      setError('Add at least one http(s) URL.');
      return null;
    }
    setPreviewLoading(true);
    try {
      const items = await postPreview({ urls: list.slice(0, 8) });
      setPreview(items);
      setPreviewedFor(listKey);

      setSelectedByUrl((prev) => {
        const next = { ...prev };
        for (const item of items) {
          if (item.ok && item.kind === 'playlist' && !next[item.url]) {
            const pastedId = highlightedVideoIdByUrl[item.url];
            const pastedEntry = pastedId
              ? item.entries.find((entry) => entry.id === pastedId)
              : null;
            next[item.url] = pastedEntry ? [pastedEntry.index] : [];
          }
        }
        return next;
      });

      return items;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Preview failed');
      return null;
    } finally {
      setPreviewLoading(false);
    }
  }

  async function handleSelectVideosMode() {
    setError(null);
    setPlaylistMode('select');
    if ((!preview || stale) && list.length && !previewLoading) {
      await onPreview();
    }
  }

  async function onDownload() {
    setError(null);
    setStarted(null);
    if (!list.length) {
      setError('Add at least one http(s) URL.');
      return;
    }

    const payload = downloadOptionsToApiPayload(options);
    if (hasPlaylist) {
      if (effectivePlaylistMode === 'single') {
        payload.noplaylist = true;
        delete payload.playlist_items;
      } else if (effectivePlaylistMode === 'all') {
        payload.noplaylist = false;
        delete payload.playlist_items;
      } else {
        if (!activePreviewPlaylist) {
          setError('Loading playlist items — wait for preview to finish, then select the videos you want.');
          return;
        }
        if (!activePlaylistRange) {
          setError('Select at least one video from the playlist below to download.');
          return;
        }
        payload.noplaylist = false;
        payload.playlist_items = activePlaylistRange;
      }
    }

    setDownloadLoading(true);
    try {
      const result = await postDownload({ urls: list, options: payload });
      setStarted(result);
      navigate('/jobs');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start the download');
    } finally {
      setDownloadLoading(false);
    }
  }

  return (
    <>
      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
      >
        <PageHeader
          eyebrow="Local-first download cockpit"
          title="Every download. One calm cockpit."
          description="Paste a link, check what the extractor sees, then send it to yt-dlp with the options you want. Files land in your library — nothing is uploaded anywhere."
          actions={
            <Badge variant="outline" className="hidden gap-1.5 border-white/10 font-normal text-zinc-400 sm:flex">
              <SparkleIcon className="size-3.5 text-violet-300" />
              1,000+ sites
            </Badge>
          }
        />
      </motion.div>

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-5">
          <SpotlightCard className="relative rounded-3xl border border-white/10 bg-[#0d0d15]/70 backdrop-blur-xl">
            <BorderBeam duration={10} delay={1} />
            <div className="relative p-4 md:p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <GooeyTabs items={MODE_ITEMS} value={mode} onChange={setMode} ariaLabel="Download mode" />
                <div className="flex items-center gap-1.5 text-[11px] text-zinc-500">
                  <Link2 className="size-3.5" />
                  {list.length ? `${list.length} link${list.length === 1 ? '' : 's'}` : 'one URL per line'}
                </div>
              </div>

              <div className="rounded-2xl border border-white/[0.07] bg-black/20 transition-colors focus-within:border-violet-400/40">
                <Textarea
                  value={urls}
                  onChange={(event) => handleUrlsChange(event.target.value)}
                  onKeyDown={(event) => {
                    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter' && list.length && !downloadLoading && !previewLoading) {
                      event.preventDefault();
                      void onDownload();
                    }
                  }}
                  placeholder={
                    mode === 'audio'
                      ? 'Paste a video or playlist URL — audio will be saved without re-encoding…'
                      : 'Paste video, playlist, or channel URLs — one per line…'
                  }
                  spellCheck={false}
                  className="min-h-[132px] resize-y border-0 bg-transparent px-4 py-3 font-mono text-xs shadow-none placeholder:text-zinc-600 focus-visible:ring-0 md:min-h-[156px]"
                  aria-label="Target URLs"
                />
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] px-3 py-2">
                  <div className="flex items-center gap-1">
                    <Button variant="ghost" size="sm" className="h-7 gap-1.5 px-2 text-[11px] text-zinc-400" onClick={onPaste}>
                      <ClipboardPaste className="size-3.5" />
                      Paste
                    </Button>
                    {urls ? (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-7 gap-1.5 px-2 text-[11px] text-zinc-400"
                        onClick={() => {
                          setUrls('');
                          setPreview(null);
                          setStarted(null);
                          setPlaylistMode(null);
                          setSelectedByUrl({});
                        }}
                      >
                        <X className="size-3.5" />
                        Clear
                      </Button>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="hidden items-center rounded border border-white/[0.07] bg-white/[0.02] px-1.5 py-0.5 font-mono text-[10px] text-zinc-500 sm:inline-flex">
                      Ctrl+Enter
                    </span>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="h-8 gap-1.5 text-zinc-300"
                      onClick={onPreview}
                      disabled={previewLoading || downloadLoading}
                    >
                      {previewLoading ? (
                        <Loader2 className="size-3.5 animate-spin" />
                      ) : (
                        <SparkleIcon className="size-3.5 text-violet-300" />
                      )}
                      {previewLoading ? 'Reading…' : 'Preview'}
                    </Button>
                    <ShimmerButton
                      type="button"
                      onClick={onDownload}
                      disabled={!list.length || downloadLoading || previewLoading}
                      className="px-5 py-2 text-xs"
                    >
                      {downloadLoading ? (
                        <Loader2 className="size-3.5 animate-spin" />
                      ) : (
                        <DownloadIcon className="size-4" />
                      )}
                      {downloadLabel}
                    </ShimmerButton>
                  </div>
                </div>
              </div>

              {hasPlaylist ? (
                <motion.div
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="mt-3 rounded-2xl border border-violet-400/25 bg-violet-500/[0.06] p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-medium text-violet-100">
                      <ListVideo className="size-4 text-violet-300" />
                      <span>Playlist detected</span>
                      <Badge
                        variant="outline"
                        className="border-violet-400/25 bg-violet-500/10 text-[10px] font-normal text-violet-200"
                      >
                        {canDownloadSingle ? 'Video + Playlist' : 'Playlist'}
                      </Badge>
                    </div>
                    {effectivePlaylistMode === 'select' && activeSelectedIndices.length > 0 ? (
                      <span className="font-mono text-[11px] text-cyan-300">
                        items {activePlaylistRange}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-zinc-400">
                    {canDownloadSingle
                      ? 'This link points to a video inside a playlist. Choose whether to download just that video, pick specific ones, or download the whole playlist.'
                      : 'Choose whether to pick specific videos from this playlist or download all of them.'}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {canDownloadSingle ? (
                      <Button
                        type="button"
                        size="sm"
                        variant={effectivePlaylistMode === 'single' ? 'default' : 'outline'}
                        className={cn(
                          'h-8 gap-1.5 text-xs',
                          effectivePlaylistMode !== 'single' && 'border-white/10 bg-white/[0.02] text-zinc-300',
                        )}
                        onClick={() => {
                          setPlaylistMode('single');
                          setError(null);
                        }}
                      >
                        <Play className="size-3.5" />
                        Only this video
                      </Button>
                    ) : null}
                    <Button
                      type="button"
                      size="sm"
                      variant={effectivePlaylistMode === 'select' ? 'default' : 'outline'}
                      className={cn(
                        'h-8 gap-1.5 text-xs',
                        effectivePlaylistMode !== 'select' && 'border-white/10 bg-white/[0.02] text-zinc-300',
                      )}
                      onClick={handleSelectVideosMode}
                      disabled={previewLoading}
                    >
                      {previewLoading && effectivePlaylistMode === 'select' ? (
                        <Loader2 className="size-3.5 animate-spin" />
                      ) : (
                        <ListChecks className="size-3.5" />
                      )}
                      Select videos
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant={effectivePlaylistMode === 'all' ? 'default' : 'outline'}
                      className={cn(
                        'h-8 gap-1.5 text-xs',
                        effectivePlaylistMode !== 'all' && 'border-white/10 bg-white/[0.02] text-zinc-300',
                      )}
                      onClick={() => {
                        setPlaylistMode('all');
                        setError(null);
                      }}
                    >
                      <ListVideo className="size-3.5" />
                      Entire playlist
                    </Button>
                  </div>
                  {effectivePlaylistMode === 'select' ? (
                    <p className="mt-2.5 text-[11px] text-zinc-400">
                      {previewLoading
                        ? 'Loading playlist entries…'
                        : activePreviewPlaylist
                          ? activeSelectedIndices.length > 0
                            ? `${activeSelectedIndices.length} video${activeSelectedIndices.length === 1 ? '' : 's'} selected — adjust your selection in the preview below.`
                            : 'Check the videos you want to download in the preview below.'
                          : 'Click "Select videos" to load the playlist items.'}
                    </p>
                  ) : null}
                </motion.div>
              ) : null}

              {error ? (
                <p className="mt-3 rounded-xl border border-red-400/25 bg-red-500/[0.07] px-3 py-2 text-xs text-red-300">
                  {error}
                </p>
              ) : null}

              {started ? (
                <motion.div
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-400/20 bg-emerald-500/[0.07] px-3 py-2 text-xs text-emerald-200"
                >
                  <span className="inline-flex items-center gap-2">
                    <Check className="size-4" />
                    Queued job <span className="font-mono text-emerald-300/80">{started.job.id}</span>
                  </span>
                  <Link to="/jobs" className="inline-flex items-center gap-1 text-emerald-300 hover:text-white">
                    Watch progress <ArrowRight className="size-3.5" />
                  </Link>
                </motion.div>
              ) : null}

              {stale ? (
                <p className="mt-2 text-[11px] text-amber-300/80">Links changed — preview again to refresh the cards.</p>
              ) : null}

              <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px] text-zinc-600">
                <span className="uppercase tracking-wider">Works with</span>
                {['YouTube', 'Vimeo', 'SoundCloud', 'Bandcamp', 'Twitch', 'Twitter/X'].map((site) => (
                  <span key={site} className="rounded-md border border-white/[0.06] bg-white/[0.02] px-1.5 py-0.5 text-zinc-500">
                    {site}
                  </span>
                ))}
              </div>
            </div>
          </SpotlightCard>

          {preview ? (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-medium text-zinc-200">Preview</h2>
                <button
                  type="button"
                  onClick={() => setPreview(null)}
                  className="text-[11px] text-zinc-500 transition-colors hover:text-white"
                >
                  Clear preview
                </button>
              </div>
              <PreviewResults
                items={preview}
                selectable={hasPlaylist && !stale}
                selectedByUrl={selectedByUrl}
                onSelectedChange={handlePlaylistSelectionChange}
                highlightedVideoIdByUrl={highlightedVideoIdByUrl}
              />
            </motion.div>
          ) : null}

          <Card className="border-white/10 bg-white/[0.025]">
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base">Download options</CardTitle>
                  <CardDescription>
                    These map to an allowlisted subset of YoutubeDL parameters. Changes save automatically.
                  </CardDescription>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={reset}
                  className="text-[11px] text-zinc-500"
                  type="button"
                >
                  <RotateCcw className="size-3.5" />
                  Reset
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              <DownloadOptionsForm value={options} onChange={setOptions} />
            </CardContent>
          </Card>
        </div>

        <aside className="space-y-4 xl:sticky xl:top-6">
          <EngineCard />

          {runtime && !runtime.ffmpeg.available ? (
            <div className="rounded-2xl border border-amber-400/25 bg-amber-500/[0.06] p-3 text-[11px] leading-relaxed text-amber-200">
              <p className="flex items-center gap-1.5 font-medium">
                <Info className="size-3.5" />
                FFmpeg missing
              </p>
              <p className="mt-1 text-amber-200/70">
                Merging streams and audio extraction will be limited. The app falls back to progressive
                formats where possible.
              </p>
            </div>
          ) : null}

          <ActiveJobsCard />

          <div className="rounded-2xl border border-white/10 bg-white/[0.025] p-4">
            <p className="flex items-center gap-2 text-xs font-medium text-zinc-300">
              <Zap className="size-3.5 text-amber-300" />
              Shortcuts
            </p>
            <div className="mt-3 space-y-2">
              <Link
                to="/library"
                className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-zinc-300 transition-colors hover:border-white/15 hover:text-white"
              >
                <span className="inline-flex items-center gap-2">
                  <FolderOpen className="size-3.5 text-zinc-400" />
                  Open library
                </span>
                <ArrowRight className="size-3.5 text-zinc-600" />
              </Link>
              <Link
                to="/terminal"
                className="flex items-center justify-between rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs text-zinc-300 transition-colors hover:border-white/15 hover:text-white"
              >
                <span className="inline-flex items-center gap-2">
                  <TerminalSquare className="size-3.5 text-zinc-400" />
                  Open CLI
                </span>
                <ArrowRight className="size-3.5 text-zinc-600" />
              </Link>
            </div>
          </div>

          <div className="rounded-2xl border border-white/[0.06] bg-white/[0.015] p-4 text-[11px] leading-relaxed text-zinc-500">
            <p className="mb-1 flex items-center gap-1.5 font-medium text-zinc-400">
              <ShieldCheck className="size-3.5 text-emerald-400" />
              Files stay local
            </p>
            Downloads write to the server's output directory. You can open, stream, or delete them from
            the Library.
          </div>
        </aside>
      </div>
    </>
  );
}
