import { CalendarDays, Eye, ListVideo, Music2, Subtitles, User } from 'lucide-react';
import { motion } from 'motion/react';
import { useState } from 'react';

import type { PlaylistPreview, PreviewItem, VideoPreview } from '@/api/client';
import { BorderBeam } from '@/components/bits/border-beam';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import { formatCount, formatDuration, formatUploadDate } from '@/lib/format';
import { cn } from '@/lib/utils';

function Thumb({ url, alt, className }: { url: string | null; alt: string; className?: string }) {
  if (!url) {
    return <div className={cn('bg-white/[0.04]', className)} />;
  }
  return (
    <img
      src={url}
      alt={alt}
      loading="lazy"
      referrerPolicy="no-referrer"
      className={cn('object-cover', className)}
    />
  );
}

function VideoCard({ item }: { item: VideoPreview }) {
  const heights = Array.from(
    new Map(
      item.formats
        .filter((f) => f.height && f.vcodec && f.vcodec !== 'none')
        .map((f) => [f.height, f.ext ?? 'mp4']),
    ).keys(),
  ).slice(0, 6);
  const audioCount = item.formats.filter((f) => f.acodec !== 'none' && f.vcodec === 'none').length;

  return (
    <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.025]">
      <BorderBeam duration={12} colorFrom="#8b5cf6" colorTo="#22d3ee" />
      <div className="grid gap-0 sm:grid-cols-[240px_1fr]">
        <div className="relative aspect-video overflow-hidden sm:aspect-auto sm:h-full">
          <Thumb url={item.thumbnail} alt={item.title ?? 'Video thumbnail'} className="size-full" />
          <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent" />
          <Badge className="absolute left-3 top-3 border-white/10 bg-black/60 text-white backdrop-blur">
            Video
          </Badge>
          <span className="absolute bottom-3 right-3 rounded-md bg-black/75 px-2 py-0.5 font-mono text-[11px] text-white">
            {formatDuration(item.duration)}
          </span>
        </div>
        <div className="flex min-w-0 flex-col gap-3 p-4 md:p-5">
          <div className="min-w-0 space-y-1">
            <h3 className="line-clamp-2 text-base font-semibold leading-snug">{item.title}</h3>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-zinc-400">
              <span className="inline-flex items-center gap-1.5">
                <User className="size-3.5" />
                {item.uploader ?? 'Unknown channel'}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Eye className="size-3.5" />
                {formatCount(item.view_count)} views
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CalendarDays className="size-3.5" />
                {formatUploadDate(item.upload_date)}
              </span>
            </div>
          </div>

          {item.description ? (
            <p className="line-clamp-2 text-xs leading-relaxed text-zinc-500">{item.description}</p>
          ) : null}

          <div className="mt-auto space-y-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] uppercase tracking-wider text-zinc-500">Video</span>
              {heights.length ? (
                heights.map((height) => (
                  <span
                    key={height}
                    className="rounded-md border border-white/10 bg-white/[0.04] px-1.5 py-0.5 font-mono text-[11px] text-zinc-300"
                  >
                    {height}p
                  </span>
                ))
              ) : (
                <span className="text-[11px] text-zinc-500">progressive only</span>
              )}
              <span className="ml-2 text-[11px] uppercase tracking-wider text-zinc-500">Audio</span>
              <span className="inline-flex items-center gap-1 rounded-md border border-white/10 bg-white/[0.04] px-1.5 py-0.5 font-mono text-[11px] text-zinc-300">
                <Music2 className="size-3" />
                {audioCount || 'muxed'}
              </span>
            </div>
            {item.subtitles.length || item.automatic_captions.length ? (
              <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-zinc-500">
                <Subtitles className="size-3.5" />
                <span className="uppercase tracking-wider">Subs</span>
                {item.subtitles.slice(0, 6).map((lang) => (
                  <span key={lang} className="rounded bg-white/[0.06] px-1.5 py-0.5 text-zinc-300">
                    {lang}
                  </span>
                ))}
                {!item.subtitles.length ? <span>auto only</span> : null}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}

function PlaylistCard({
  item,
  selectable = false,
  selectedIndices,
  onSelectedIndicesChange,
  highlightedVideoId = null,
}: {
  item: PlaylistPreview;
  selectable?: boolean;
  selectedIndices?: number[];
  onSelectedIndicesChange?: (indices: number[]) => void;
  highlightedVideoId?: string | null;
}) {
  const [expanded, setExpanded] = useState(selectable);
  const entries = expanded ? item.entries : item.entries.slice(0, 6);
  const cover = item.thumbnail ?? item.entries[0]?.thumbnails.at(-1)?.url ?? null;
  const selectedSet = new Set(selectedIndices ?? []);
  const pastedEntry = highlightedVideoId
    ? item.entries.find((entry) => entry.id === highlightedVideoId) ?? null
    : null;
  const allIndices = item.entries.map((entry) => entry.index);
  const selectedCount = selectedSet.size;

  function toggleIndex(index: number) {
    if (!onSelectedIndicesChange) return;
    const next = new Set(selectedSet);
    if (next.has(index)) {
      next.delete(index);
    } else {
      next.add(index);
    }
    onSelectedIndicesChange(Array.from(next).sort((a, b) => a - b));
  }

  return (
    <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.025]">
      <BorderBeam duration={14} colorFrom="#22d3ee" colorTo="#a78bfa" delay={2} />
      <div className="flex flex-wrap items-start gap-4 p-4 md:p-5">
        <div className="relative h-20 w-32 shrink-0 overflow-hidden rounded-xl border border-white/10 bg-black">
          <Thumb url={cover} alt={item.title ?? 'Playlist'} className="size-full" />
          <div className="absolute inset-0 bg-gradient-to-t from-black/60 to-transparent" />
          <span className="absolute bottom-1.5 right-1.5 rounded bg-black/80 px-1.5 py-0.5 font-mono text-[10px]">
            {item.item_count}
          </span>
        </div>
        <div className="min-w-0 flex-1">
          <Badge className="mb-2 border-violet-400/20 bg-violet-500/10 text-violet-200">Playlist</Badge>
          <h3 className="line-clamp-1 text-base font-semibold">{item.title}</h3>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 text-xs text-zinc-400">
            <span className="inline-flex items-center gap-1.5">
              <ListVideo className="size-3.5" />
              {item.item_count} items
            </span>
            <span>{item.uploader ?? 'Unknown channel'}</span>
          </p>
        </div>
      </div>

      {selectable && onSelectedIndicesChange ? (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] bg-white/[0.02] px-4 py-2">
          <span className="text-[11px] text-zinc-300">
            <span className="font-mono text-violet-300">{selectedCount}</span> of{' '}
            <span className="font-mono">{item.entries.length}</span> selected
            {item.entries_truncated ? ` (first ${item.entries.length} loaded)` : ''}
          </span>
          <div className="flex flex-wrap items-center gap-1">
            {pastedEntry ? (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 px-2 text-[11px] text-cyan-300 hover:text-cyan-200"
                onClick={() => onSelectedIndicesChange([pastedEntry.index])}
              >
                Only pasted
              </Button>
            ) : null}
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-[11px] text-zinc-300"
              onClick={() => onSelectedIndicesChange(allIndices)}
            >
              Select all
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-[11px] text-zinc-400"
              onClick={() => onSelectedIndicesChange([])}
              disabled={selectedCount === 0}
            >
              Clear
            </Button>
          </div>
        </div>
      ) : null}

      <div className="divide-y divide-white/[0.05] border-t border-white/[0.06]">
        {entries.map((entry, index) => {
          const isSelected = selectedSet.has(entry.index);
          const isPasted = Boolean(highlightedVideoId && entry.id === highlightedVideoId);

          if (selectable && onSelectedIndicesChange) {
            return (
              <motion.label
                key={`${entry.id ?? entry.index}-${entry.index}`}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: Math.min(index * 0.015, 0.2) }}
                className={cn(
                  'flex cursor-pointer items-center gap-3 px-4 py-2.5 transition-colors hover:bg-white/[0.03]',
                  isSelected && 'bg-violet-500/[0.08]',
                )}
              >
                <Checkbox
                  checked={isSelected}
                  onCheckedChange={() => toggleIndex(entry.index)}
                  aria-label={`Select ${entry.title ?? `item ${entry.index}`}`}
                />
                <span className="w-6 text-right font-mono text-[11px] text-zinc-600">{entry.index}</span>
                <div className="h-9 w-16 shrink-0 overflow-hidden rounded border border-white/10 bg-white/[0.04]">
                  <Thumb url={entry.thumbnails.at(-1)?.url ?? null} alt="" className="size-full" />
                </div>
                <div className="flex min-w-0 flex-1 items-center gap-2">
                  <p className={cn('min-w-0 truncate text-xs', isSelected ? 'text-white' : 'text-zinc-300')}>
                    {entry.title}
                  </p>
                  {isPasted ? (
                    <Badge
                      variant="outline"
                      className="shrink-0 border-cyan-400/30 bg-cyan-500/10 px-1.5 py-0 text-[10px] font-normal text-cyan-200"
                    >
                      Pasted
                    </Badge>
                  ) : null}
                </div>
                <span className="font-mono text-[11px] text-zinc-500">{formatDuration(entry.duration)}</span>
              </motion.label>
            );
          }

          return (
            <motion.div
              key={`${entry.id ?? entry.index}-${entry.index}`}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: Math.min(index * 0.02, 0.2) }}
              className="flex items-center gap-3 px-4 py-2.5"
            >
              <span className="w-6 text-right font-mono text-[11px] text-zinc-600">{entry.index}</span>
              <div className="h-9 w-16 shrink-0 overflow-hidden rounded border border-white/10 bg-white/[0.04]">
                <Thumb url={entry.thumbnails.at(-1)?.url ?? null} alt="" className="size-full" />
              </div>
              <div className="flex min-w-0 flex-1 items-center gap-2">
                <p className="min-w-0 truncate text-xs text-zinc-300">{entry.title}</p>
                {isPasted ? (
                  <Badge
                    variant="outline"
                    className="shrink-0 border-cyan-400/30 bg-cyan-500/10 px-1.5 py-0 text-[10px] font-normal text-cyan-200"
                  >
                    Pasted
                  </Badge>
                ) : null}
              </div>
              <span className="font-mono text-[11px] text-zinc-500">{formatDuration(entry.duration)}</span>
            </motion.div>
          );
        })}
      </div>

      {item.entries.length > 6 || item.entries_truncated ? (
        <div className="flex items-center justify-between border-t border-white/[0.06] px-4 py-2">
          <span className="text-[11px] text-zinc-500">
            {item.entries_truncated
              ? `Showing first ${item.entries.length} of ${item.item_count}`
              : `${item.entries.length} preview items`}
          </span>
          <Button variant="ghost" size="sm" onClick={() => setExpanded((v) => !v)}>
            {expanded ? 'Show less' : `Show all (${item.entries.length})`}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

export function PreviewResults({
  items,
  selectable = false,
  selectedByUrl,
  onSelectedChange,
  highlightedVideoIdByUrl,
}: {
  items: PreviewItem[];
  selectable?: boolean;
  selectedByUrl?: Record<string, number[]>;
  onSelectedChange?: (url: string, indices: number[]) => void;
  highlightedVideoIdByUrl?: Record<string, string | null>;
}) {
  return (
    <div className="space-y-3">
      {items.map((item, index) =>
        item.ok ? (
          item.kind === 'playlist' ? (
            <PlaylistCard
              key={`${item.url}-${index}`}
              item={item}
              selectable={selectable}
              selectedIndices={selectedByUrl?.[item.url]}
              onSelectedIndicesChange={
                onSelectedChange ? (indices) => onSelectedChange(item.url, indices) : undefined
              }
              highlightedVideoId={highlightedVideoIdByUrl?.[item.url] ?? null}
            />
          ) : (
            <VideoCard key={`${item.url}-${index}`} item={item} />
          )
        ) : (
          <div
            key={`${item.url}-${index}`}
            className="rounded-2xl border border-destructive/30 bg-destructive/5 p-4 text-sm text-red-300"
          >
            <p className="font-medium">Could not read {item.url}</p>
            <p className="mt-1 text-xs text-red-200/70">{item.error}</p>
          </div>
        ),
      )}
    </div>
  );
}
