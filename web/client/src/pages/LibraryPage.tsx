import { AnimatePresence, motion } from 'motion/react';
import {
  Check,
  Copy,
  FileAudio,
  FileVideo2,
  FileArchive,
  FolderOpen,
  HardDrive,
  Loader2,
  RefreshCw,
  Search,
  Trash2,
  Download as DownloadIcon,
  Music2,
  Film,
  Inbox,
} from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';

import { deleteFile, fetchFiles, fileDownloadUrl, type FileEntry, type FilesResponse } from '@/api/client';
import { NumberTicker } from '@/components/bits/number-ticker';
import { PageHeader } from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { GooeyTabs } from '@/components/bits/gooey-tabs';
import { formatBytes, formatRelative } from '@/lib/format';
import { copyText, joinLocalPath } from '@/lib/path';
import { cn } from '@/lib/utils';

type Kind = 'all' | 'audio' | 'video' | 'other';
type Sort = 'newest' | 'largest' | 'name';

const KIND_TABS = [
  { value: 'all' as const, label: 'All' },
  { value: 'audio' as const, label: 'Audio' },
  { value: 'video' as const, label: 'Video' },
  { value: 'other' as const, label: 'Other' },
];

function iconFor(kind: FileEntry['kind']) {
  if (kind === 'audio') return FileAudio;
  if (kind === 'video') return FileVideo2;
  return FileArchive;
}

function toneFor(kind: FileEntry['kind']) {
  if (kind === 'audio') return 'text-cyan-300 border-cyan-400/20 bg-cyan-500/[0.08]';
  if (kind === 'video') return 'text-violet-300 border-violet-400/20 bg-violet-500/[0.08]';
  return 'text-zinc-300 border-white/10 bg-white/[0.05]';
}

export function LibraryPage() {
  const [data, setData] = useState<FilesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState<Kind>('all');
  const [sort, setSort] = useState<Sort>('newest');
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [deleting, setDeleting] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  async function onCopyPath(key: string, text: string) {
    const ok = await copyText(text);
    if (!ok) return;
    setCopiedKey(key);
    window.setTimeout(() => {
      setCopiedKey((current) => (current === key ? null : current));
    }, 1800);
  }

  const load = useCallback(async () => {
    try {
      const next = await fetchFiles();
      setData(next);
      setError(null);
      setSelected((current) => {
        const valid = new Set(next.files.map((file) => file.relpath));
        return new Set([...current].filter((path) => valid.has(path)));
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load library');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 5000);
    return () => window.clearInterval(timer);
  }, [load]);

  const counts = useMemo(() => {
    const files = data?.files ?? [];
    return {
      audio: files.filter((file) => file.kind === 'audio').length,
      video: files.filter((file) => file.kind === 'video').length,
      other: files.filter((file) => file.kind === 'other').length,
    };
  }, [data]);

  const visible = useMemo(() => {
    let files = [...(data?.files ?? [])];
    if (kind !== 'all') files = files.filter((file) => file.kind === kind);
    const q = query.trim().toLowerCase();
    if (q) files = files.filter((file) => file.relpath.toLowerCase().includes(q));
    if (sort === 'largest') files.sort((a, b) => b.size - a.size);
    else if (sort === 'name') files.sort((a, b) => a.name.localeCompare(b.name));
    else files.sort((a, b) => b.mtime - a.mtime);
    return files;
  }, [data, kind, query, sort]);

  const selectedSize = useMemo(
    () =>
      (data?.files ?? [])
        .filter((file) => selected.has(file.relpath))
        .reduce((sum, file) => sum + file.size, 0),
    [data, selected],
  );

  function toggle(path: string) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  }

  async function remove(paths: string[]) {
    if (!paths.length) return;
    const label = paths.length === 1 ? paths[0].split(/[\\/]/).pop() : `${paths.length} files`;
    if (!window.confirm(`Delete ${label}? This removes the file from disk and cannot be undone.`)) return;
    setDeleting(true);
    try {
      for (const path of paths) {
        await deleteFile(path);
      }
      setSelected(new Set());
      await load();
    } catch (err) {
      window.alert(err instanceof Error ? err.message : 'Delete failed');
    } finally {
      setDeleting(false);
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Output directory"
        title="Library"
        description="Everything yt-dlp has written to the output folder. Download, inspect or clean up files without leaving the app."
        actions={
          <Button variant="outline" size="sm" className="gap-1.5" onClick={() => void load()}>
            <RefreshCw className={cn('size-3.5', loading && 'animate-spin')} />
            Refresh
          </Button>
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.025] p-4">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-violet-400/70 to-transparent" />
          <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500">
            <HardDrive className="size-3.5" /> Total size
          </p>
          <p className="mt-2 font-display text-2xl font-semibold">
            {data ? formatBytes(data.total_size) : '—'}
          </p>
        </div>
        <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.025] p-4">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-cyan-400/70 to-transparent" />
          <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500">
            <Music2 className="size-3.5" /> Audio
          </p>
          <p className="mt-2 font-display text-2xl font-semibold">
            <NumberTicker value={counts.audio} />
          </p>
        </div>
        <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.025] p-4">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-indigo-400/70 to-transparent" />
          <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500">
            <Film className="size-3.5" /> Video
          </p>
          <p className="mt-2 font-display text-2xl font-semibold">
            <NumberTicker value={counts.video} />
          </p>
        </div>
        <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.025] p-4">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-emerald-400/70 to-transparent" />
          <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500">
            <FolderOpen className="size-3.5" /> Files
          </p>
          <p className="mt-2 font-display text-2xl font-semibold">
            <NumberTicker value={data?.count ?? 0} />
          </p>
        </div>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-zinc-500" />
          <Input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search filenames…"
            className="h-9 border-white/10 bg-white/[0.03] pl-9 text-sm"
            aria-label="Search library"
          />
        </div>
        <GooeyTabs items={KIND_TABS} value={kind} onChange={setKind} ariaLabel="File kind" />
        <select
          value={sort}
          onChange={(event) => setSort(event.target.value as Sort)}
          aria-label="Sort files"
          className="h-9 rounded-lg border border-white/10 bg-[#0d0d15] px-3 text-xs text-zinc-300 outline-none focus:border-violet-400/40"
        >
          <option value="newest">Newest first</option>
          <option value="largest">Largest first</option>
          <option value="name">Name A–Z</option>
        </select>
      </div>

      {data ? (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.06] bg-white/[0.015] px-3 py-2">
          <div className="flex min-w-0 items-center gap-2">
            <p className="min-w-0 truncate font-mono text-[11px] text-zinc-500" title={data.dir}>
              <span className="text-zinc-600">output/</span> {data.dir}
            </p>
            <button
              type="button"
              onClick={() => void onCopyPath('__dir__', data.dir)}
              className={cn(
                'inline-flex h-6 shrink-0 items-center gap-1 rounded-md border px-1.5 text-[10px] transition-colors',
                copiedKey === '__dir__'
                  ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300'
                  : 'border-white/[0.08] bg-white/[0.03] text-zinc-400 hover:border-white/20 hover:text-white',
              )}
              title={`Copy folder path: ${data.dir}`}
              aria-label="Copy output folder path"
            >
              {copiedKey === '__dir__' ? <Check className="size-3" /> : <Copy className="size-3" />}
              {copiedKey === '__dir__' ? 'Copied' : 'Copy dir'}
            </button>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[11px] text-zinc-500">
              {visible.length} shown{selected.size ? ` · ${selected.size} selected (${formatBytes(selectedSize)})` : ''}
            </span>
            {selected.size ? (
              <Button
                variant="outline"
                size="sm"
                className="h-7 gap-1.5 border-red-400/25 text-red-300 hover:bg-red-500/10"
                disabled={deleting}
                onClick={() => void remove([...selected])}
              >
                {deleting ? <Loader2 className="size-3 animate-spin" /> : <Trash2 className="size-3" />}
                Delete selected
              </Button>
            ) : null}
          </div>
        </div>
      ) : null}

      {error ? (
        <div className="mb-4 rounded-2xl border border-red-400/25 bg-red-500/[0.06] px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      ) : null}

      {!loading && !visible.length ? (
        <div className="rounded-3xl border border-dashed border-white/12 bg-white/[0.015] px-6 py-14 text-center">
          <span className="mx-auto grid size-12 place-items-center rounded-2xl border border-white/10 bg-white/[0.04]">
            <Inbox className="size-5 text-zinc-400" />
          </span>
          <h2 className="mt-4 font-display text-lg font-semibold">
            {query || kind !== 'all' ? 'Nothing matches' : 'Library is empty'}
          </h2>
          <p className="mx-auto mt-1 max-w-sm text-sm text-zinc-500">
            {query || kind !== 'all'
              ? 'Try a different search or filter.'
              : 'Downloads will appear here as soon as the worker finishes a job.'}
          </p>
          <Button asChild size="sm" className="mt-5">
            <Link to="/">Start a download</Link>
          </Button>
        </div>
      ) : null}

      <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
        <AnimatePresence initial={false}>
          {visible.map((file) => {
            const Icon = iconFor(file.kind);
            const isSelected = selected.has(file.relpath);
            return (
              <motion.div
                key={file.relpath}
                layout
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.98 }}
                className={cn(
                  'group relative flex flex-col gap-3 rounded-2xl border bg-white/[0.025] p-3.5 transition-colors',
                  isSelected ? 'border-violet-400/40 bg-violet-500/[0.06]' : 'border-white/10 hover:border-white/20',
                )}
              >
                <div className="flex items-start gap-3">
                  <button
                    type="button"
                    onClick={() => toggle(file.relpath)}
                    aria-pressed={isSelected}
                    aria-label={`Select ${file.name}`}
                    className={cn(
                      'mt-0.5 grid size-5 shrink-0 place-items-center rounded-md border transition-colors',
                      isSelected
                        ? 'border-violet-400 bg-violet-500 text-white'
                        : 'border-white/20 text-transparent hover:border-white/40',
                    )}
                  >
                    <svg viewBox="0 0 16 16" className="size-3" fill="none" stroke="currentColor" strokeWidth="2.5">
                      <path d="m3 8 3.5 3.5L13 5" />
                    </svg>
                  </button>
                  <span className={cn('grid size-9 shrink-0 place-items-center rounded-xl border', toneFor(file.kind))}>
                    <Icon className="size-4" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="line-clamp-2 break-all text-xs font-medium leading-snug text-zinc-100" title={file.relpath}>
                      {file.name}
                    </p>
                    <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[10px] text-zinc-500">
                      <span className="uppercase">{file.ext || 'file'}</span>
                      <span>·</span>
                      <span className="font-mono">{formatBytes(file.size)}</span>
                      <span>·</span>
                      <span>{formatRelative(file.mtime)}</span>
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-1.5">
                  <a
                    href={fileDownloadUrl(file.relpath)}
                    className="inline-flex h-7 flex-1 items-center justify-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.03] text-[11px] text-zinc-300 transition-colors hover:border-white/20 hover:text-white"
                    download
                  >
                    <DownloadIcon className="size-3" />
                    Download
                  </a>
                  <button
                    type="button"
                    onClick={() =>
                      void onCopyPath(file.relpath, data ? joinLocalPath(data.dir, file.relpath) : file.relpath)
                    }
                    className={cn(
                      'inline-flex h-7 shrink-0 items-center justify-center gap-1 rounded-lg border px-2 text-[11px] transition-colors',
                      copiedKey === file.relpath
                        ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300'
                        : 'border-white/10 text-zinc-400 hover:border-white/20 hover:text-white',
                    )}
                    title={data ? joinLocalPath(data.dir, file.relpath) : file.relpath}
                    aria-label={`Copy path for ${file.name}`}
                  >
                    {copiedKey === file.relpath ? <Check className="size-3" /> : <Copy className="size-3" />}
                    {copiedKey === file.relpath ? 'Copied' : 'Path'}
                  </button>
                  <button
                    type="button"
                    onClick={() => void remove([file.relpath])}
                    disabled={deleting}
                    className="grid size-7 shrink-0 place-items-center rounded-lg border border-white/10 text-zinc-500 transition-colors hover:border-red-400/30 hover:text-red-300"
                    aria-label={`Delete ${file.name}`}
                  >
                    <Trash2 className="size-3" />
                  </button>
                </div>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>

      {deleting ? (
        <Badge variant="outline" className="fixed bottom-4 right-4 z-50 gap-1.5 border-white/10 bg-[#0b0b12]/90 py-1.5 backdrop-blur">
          <Loader2 className="size-3 animate-spin" />
          Deleting…
        </Badge>
      ) : null}
    </>
  );
}
