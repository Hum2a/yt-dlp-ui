import { AnimatePresence, motion } from 'motion/react';
import {
  AlertTriangle,
  Check,
  ChevronDown,
  Clock3,
  Copy,
  FileAudio,
  FileVideo2,
  Gauge,
  ListVideo,
  Loader2,
  RotateCcw,
  XCircle,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';

import { fileDownloadUrl, type Job } from '@/api/client';
import { DownloadIcon, TrashIcon } from '@/components/bits/animated-icons';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  formatBytes,
  formatDuration,
  formatRelative,
  formatSpeed,
  hostOf,
} from '@/lib/format';
import { copyText, joinLocalPath } from '@/lib/path';
import { cn } from '@/lib/utils';

const STATUS: Record<
  Job['status'],
  { label: string; badge: string; bar: string; dot: string }
> = {
  queued: {
    label: 'Queued',
    badge: 'border-white/10 bg-white/[0.04] text-zinc-300',
    bar: 'from-zinc-500 to-zinc-400',
    dot: 'bg-zinc-400',
  },
  running: {
    label: 'Downloading',
    badge: 'border-violet-400/25 bg-violet-500/10 text-violet-200',
    bar: 'from-violet-500 via-indigo-400 to-cyan-400',
    dot: 'bg-violet-400',
  },
  completed: {
    label: 'Completed',
    badge: 'border-emerald-400/25 bg-emerald-500/10 text-emerald-300',
    bar: 'from-emerald-500 to-teal-400',
    dot: 'bg-emerald-400',
  },
  failed: {
    label: 'Failed',
    badge: 'border-red-400/25 bg-red-500/10 text-red-300',
    bar: 'from-red-600 to-rose-400',
    dot: 'bg-red-400',
  },
  cancelled: {
    label: 'Cancelled',
    badge: 'border-amber-400/25 bg-amber-500/10 text-amber-300',
    bar: 'from-amber-600 to-orange-400',
    dot: 'bg-amber-400',
  },
};

function FileRow({
  file,
  downloadDir,
}: {
  file: Job['files'][number];
  downloadDir?: string | null;
}) {
  const [copied, setCopied] = useState(false);
  const Icon = file.kind === 'audio' ? FileAudio : file.kind === 'video' ? FileVideo2 : DownloadIcon;
  const localPath = downloadDir ? joinLocalPath(downloadDir, file.relpath) : file.relpath;

  async function onCopyPath() {
    const ok = await copyText(localPath);
    if (!ok) return;
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className="group flex items-center gap-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2 transition-colors hover:border-white/15 hover:bg-white/[0.05]">
      <a
        href={fileDownloadUrl(file.relpath)}
        className="flex min-w-0 flex-1 items-center gap-3"
        download
        title={`Download ${file.name}`}
      >
        <Icon className="size-4 shrink-0 text-zinc-400 group-hover:text-violet-300" />
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs text-zinc-300">{file.name}</p>
          <p className="truncate font-mono text-[10px] text-zinc-500" title={localPath}>
            {localPath}
          </p>
        </div>
        <span className="shrink-0 font-mono text-[11px] text-zinc-500">{formatBytes(file.size)}</span>
      </a>
      <button
        type="button"
        onClick={() => void onCopyPath()}
        title={`Copy path: ${localPath}`}
        aria-label={`Copy path for ${file.name}`}
        className={cn(
          'inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border px-2 text-[11px] transition-colors',
          copied
            ? 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300'
            : 'border-white/[0.08] bg-white/[0.03] text-zinc-400 hover:border-white/20 hover:text-white',
        )}
      >
        {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
        <span className="hidden sm:inline">{copied ? 'Copied' : 'Copy path'}</span>
      </button>
      <a
        href={fileDownloadUrl(file.relpath)}
        download
        aria-label={`Download ${file.name}`}
        title={`Download ${file.name}`}
        className="grid size-7 shrink-0 place-items-center rounded-lg text-zinc-500 transition-colors hover:bg-white/[0.06] hover:text-white"
      >
        <DownloadIcon className="size-4" />
      </a>
    </div>
  );
}

export function JobCard({
  job,
  downloadDir,
  onCancel,
  onRemove,
  onRetry,
}: {
  job: Job;
  downloadDir?: string | null;
  onCancel: (id: string) => void;
  onRemove: (id: string) => void;
  onRetry?: (job: Job) => void;
}) {
  const [showLogs, setShowLogs] = useState(false);
  const [urlCopied, setUrlCopied] = useState(false);
  const logRef = useRef<HTMLPreElement>(null);
  const status = STATUS[job.status];
  const active = job.status === 'running' || job.status === 'queued';
  const canRetry = (job.status === 'failed' || job.status === 'cancelled') && job.urls.length > 0;
  const title = job.title ?? job.current_title ?? job.current_filename ?? job.urls[0] ?? 'Download';
  const files = job.files.filter((file) => file.kind !== 'other' || !file.name.endsWith('.log'));

  async function onCopyUrls() {
    const ok = await copyText(job.urls.join('\n'));
    if (!ok) return;
    setUrlCopied(true);
    window.setTimeout(() => setUrlCopied(false), 1800);
  }

  useEffect(() => {
    if (showLogs && logRef.current) {
      logRef.current.scrollTop = logRef.current.scrollHeight;
    }
  }, [job.logs, showLogs]);

  return (
    <div
      className={cn(
        'relative overflow-hidden rounded-2xl border bg-white/[0.025] transition-colors',
        job.status === 'running'
          ? 'border-violet-400/25 shadow-[0_0_50px_-20px_rgba(139,92,246,0.7)]'
          : job.status === 'failed'
            ? 'border-red-400/20'
            : 'border-white/10',
      )}
    >
      {job.status === 'running' ? (
        <div className="absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,#8b5cf6,#22d3ee,transparent)]" />
      ) : null}

      <div className="flex flex-wrap items-start justify-between gap-3 p-4 md:p-5">
        <div className="flex min-w-0 items-start gap-3">
          <span className="relative mt-0.5 grid size-9 shrink-0 place-items-center rounded-xl border border-white/10 bg-white/[0.04]">
            {job.status === 'running' ? (
              <Loader2 className="size-4 animate-spin text-violet-300" />
            ) : job.status === 'failed' ? (
              <AlertTriangle className="size-4 text-red-400" />
            ) : job.status === 'cancelled' ? (
              <XCircle className="size-4 text-amber-400" />
            ) : (
              <DownloadIcon className="size-4 text-emerald-300" />
            )}
          </span>
          <div className="min-w-0">
            <p className="line-clamp-1 text-sm font-medium text-zinc-100">{title}</p>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-500">
              <span className="font-mono">{job.id}</span>
              <span>{hostOf(job.urls[0] ?? '')}</span>
              <span className="inline-flex items-center gap-1">
                <Clock3 className="size-3" />
                {formatRelative(job.started_at ?? job.created_at)}
              </span>
              {job.playlist_count ? (
                <span className="inline-flex items-center gap-1">
                  <ListVideo className="size-3" />
                  {job.playlist_index ?? 0}/{job.playlist_count}
                </span>
              ) : null}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Badge className={cn('gap-1.5 border font-normal', status.badge)}>
            <span className={cn('size-1.5 rounded-full', status.dot, job.status === 'running' && 'animate-pulse')} />
            {status.label}
          </Badge>
          {job.urls.length ? (
            <Button
              variant="ghost"
              size="sm"
              className={cn(
                'h-7 gap-1 px-2 text-[11px]',
                urlCopied ? 'text-emerald-300' : 'text-zinc-400 hover:text-white',
              )}
              onClick={() => void onCopyUrls()}
              title={job.urls.join('\n')}
              aria-label="Copy source URL"
            >
              {urlCopied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
              <span className="hidden sm:inline">{urlCopied ? 'Copied' : 'URL'}</span>
            </Button>
          ) : null}
          {canRetry && onRetry ? (
            <Button
              variant="ghost"
              size="sm"
              className="h-7 gap-1 px-2 text-[11px] text-violet-300 hover:text-white"
              onClick={() => onRetry(job)}
            >
              <RotateCcw className="size-3.5" />
              Retry
            </Button>
          ) : null}
          {active ? (
            <Button variant="ghost" size="sm" className="text-zinc-400 hover:text-white" onClick={() => onCancel(job.id)}>
              Cancel
            </Button>
          ) : (
            <Button
              variant="ghost"
              size="icon"
              className="text-zinc-500 hover:text-red-300"
              onClick={() => onRemove(job.id)}
              aria-label="Remove job"
            >
              <TrashIcon className="size-4" />
            </Button>
          )}
        </div>
      </div>

      <div className="space-y-3 px-4 pb-4 md:px-5 md:pb-5">
        {active ? (
          <div className="space-y-2">
            <div className="relative h-2 overflow-hidden rounded-full bg-white/[0.06]">
              <motion.div
                className={cn('progress-stripes h-full rounded-full bg-gradient-to-r', status.bar)}
                initial={false}
                animate={{ width: `${Math.max(job.percent, 1.5)}%` }}
                transition={{ type: 'spring', stiffness: 120, damping: 24 }}
              />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-400">
              <span className="font-mono text-zinc-200">{job.percent.toFixed(1)}%</span>
              <span className="text-zinc-500">
                {job.stage}
                {job.current_filename ? ` · ${job.current_filename.split(/[\\/]/).pop()}` : ''}
              </span>
            </div>
          </div>
        ) : null}

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Stat icon={Gauge} label="Speed" value={formatSpeed(job.speed)} />
          <Stat icon={Clock3} label="ETA" value={job.eta ? formatDuration(job.eta) : '—'} />
          <Stat
            icon={DownloadIcon}
            label="Downloaded"
            value={`${formatBytes(job.downloaded_bytes)}${job.total_bytes ? ` / ${formatBytes(job.total_bytes)}` : ''}`}
          />
          <Stat icon={ListVideo} label="Files" value={String(files.length)} />
        </div>

        {job.error ? (
          <div className="rounded-xl border border-red-400/20 bg-red-500/[0.06] px-3 py-2 text-xs text-red-300">
            {job.error}
          </div>
        ) : null}

        {files.length ? (
          <div className="space-y-1.5">
            {files.slice(0, 6).map((file) => (
              <FileRow key={file.relpath} file={file} downloadDir={downloadDir} />
            ))}
            {files.length > 6 ? (
              <p className="px-1 text-[11px] text-zinc-500">+{files.length - 6} more file(s)</p>
            ) : null}
          </div>
        ) : null}

        {job.logs?.length ? (
          <div className="overflow-hidden rounded-xl border border-white/[0.06] bg-black/20">
            <button
              type="button"
              onClick={() => setShowLogs((v) => !v)}
              className="flex w-full items-center justify-between px-3 py-2 text-[11px] text-zinc-400 transition-colors hover:text-zinc-200"
            >
              <span>Logs ({job.logs.length} lines)</span>
              <ChevronDown className={cn('size-3.5 transition-transform', showLogs && 'rotate-180')} />
            </button>
            <AnimatePresence initial={false}>
              {showLogs ? (
                <motion.div
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: 'auto', opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  transition={{ duration: 0.18 }}
                >
                  <pre
                    ref={logRef}
                    className="max-h-64 overflow-auto border-t border-white/[0.06] px-3 py-2 font-mono text-[11px] leading-relaxed text-zinc-400"
                  >
                    {job.logs.join('\n')}
                  </pre>
                </motion.div>
              ) : null}
            </AnimatePresence>
          </div>
        ) : null}
      </div>
    </div>
  );
}

function Stat({
  icon: Icon,
  label,
  value,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2">
      <p className="flex items-center gap-1.5 text-[10px] uppercase tracking-wider text-zinc-500">
        <Icon className="size-3" />
        {label}
      </p>
      <p className="mt-1 truncate text-xs font-medium text-zinc-200">{value}</p>
    </div>
  );
}
