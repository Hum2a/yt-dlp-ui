import { AnimatePresence, motion } from 'motion/react';
import {
  ArrowRight,
  CheckCircle2,
  DownloadCloud,
  ListChecks,
  Loader2,
  RefreshCw,
  AlertTriangle,
  Inbox,
} from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';

import { cancelJob, deleteJob, postDownload, type Job } from '@/api/client';
import { JobCard } from '@/components/JobCard';
import { NumberTicker } from '@/components/bits/number-ticker';
import { PageHeader } from '@/components/PageHeader';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { GooeyTabs } from '@/components/bits/gooey-tabs';
import { useJobs } from '@/hooks/useJobs';
import { useRuntime } from '@/hooks/useRuntime';
import { formatBytes } from '@/lib/format';
import { cn } from '@/lib/utils';

type Filter = 'all' | 'active' | 'done' | 'failed';

const FILTERS = [
  { value: 'all' as const, label: 'All' },
  { value: 'active' as const, label: 'Active' },
  { value: 'done' as const, label: 'Done' },
  { value: 'failed' as const, label: 'Issues' },
];

function StatCard({
  icon: Icon,
  label,
  value,
  suffix,
  tone,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: number;
  suffix?: string;
  tone: string;
}) {
  return (
    <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.025] p-4">
      <div className={cn('absolute inset-x-0 top-0 h-px', tone)} />
      <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-zinc-500">
        <Icon className="size-3.5" />
        {label}
      </p>
      <p className="mt-2 font-display text-2xl font-semibold text-zinc-100">
        <NumberTicker value={value} suffix={suffix} />
      </p>
    </div>
  );
}

export function JobsPage() {
  const { jobs, error, loading, refresh, setJobs } = useJobs(1500);
  const runtime = useRuntime();
  const [filter, setFilter] = useState<Filter>('all');
  const [busyId, setBusyId] = useState<string | null>(null);

  const counts = useMemo(() => {
    return {
      all: jobs.length,
      active: jobs.filter((job) => job.status === 'running' || job.status === 'queued').length,
      done: jobs.filter((job) => job.status === 'completed').length,
      failed: jobs.filter((job) => job.status === 'failed' || job.status === 'cancelled').length,
      bytes: jobs.reduce((sum, job) => sum + job.downloaded_bytes, 0),
    };
  }, [jobs]);

  const visible = useMemo(() => {
    const sorted = [...jobs].sort((a, b) => b.created_at - a.created_at);
    if (filter === 'active') {
      return sorted.filter((job) => job.status === 'running' || job.status === 'queued');
    }
    if (filter === 'done') return sorted.filter((job) => job.status === 'completed');
    if (filter === 'failed') {
      return sorted.filter((job) => job.status === 'failed' || job.status === 'cancelled');
    }
    return sorted;
  }, [filter, jobs]);

  async function onCancel(id: string) {
    setBusyId(id);
    try {
      const next = await cancelJob(id);
      setJobs((current) => current.map((job) => (job.id === next.id ? next : job)));
    } catch (err) {
      window.alert(err instanceof Error ? err.message : 'Could not cancel job');
    } finally {
      setBusyId(null);
      void refresh();
    }
  }

  async function onRemove(id: string) {
    if (!window.confirm('Remove this job from the queue? Downloaded files are kept.')) return;
    setBusyId(id);
    try {
      await deleteJob(id);
      setJobs((current) => current.filter((job) => job.id !== id));
    } catch (err) {
      window.alert(err instanceof Error ? err.message : 'Could not remove job');
    } finally {
      setBusyId(null);
    }
  }

  async function onRetry(job: Job) {
    setBusyId(job.id);
    try {
      const result = await postDownload({ urls: job.urls, options: job.options ?? {} });
      setJobs((current) => [result.job, ...current]);
    } catch (err) {
      window.alert(err instanceof Error ? err.message : 'Could not retry job');
    } finally {
      setBusyId(null);
      void refresh();
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="Live queue"
        title="Jobs"
        description="Every download the worker is running, with live progress, speed, ETA and raw yt-dlp logs. Nothing here leaves your machine."
        actions={
          <Button variant="outline" size="sm" onClick={() => void refresh()} className="gap-1.5">
            <RefreshCw className={cn('size-3.5', loading && 'animate-spin')} />
            Refresh
          </Button>
        }
      />

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          icon={ListChecks}
          label="Total jobs"
          value={counts.all}
          tone="bg-gradient-to-r from-transparent via-violet-400/70 to-transparent"
        />
        <StatCard
          icon={DownloadCloud}
          label="Active"
          value={counts.active}
          tone="bg-gradient-to-r from-transparent via-cyan-400/70 to-transparent"
        />
        <StatCard
          icon={CheckCircle2}
          label="Completed"
          value={counts.done}
          tone="bg-gradient-to-r from-transparent via-emerald-400/70 to-transparent"
        />
        <StatCard
          icon={AlertTriangle}
          label="Issues"
          value={counts.failed}
          tone="bg-gradient-to-r from-transparent via-amber-400/70 to-transparent"
        />
      </div>

      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <GooeyTabs items={FILTERS} value={filter} onChange={setFilter} ariaLabel="Job filter" />
        <p className="text-[11px] text-zinc-500">
          {counts.active ? (
            <span className="inline-flex items-center gap-1.5">
              <Loader2 className="size-3 animate-spin text-violet-300" />
              Worker busy · {formatBytes(counts.bytes)} transferred
            </span>
          ) : (
            `Polling every 1.5s · ${formatBytes(counts.bytes)} transferred`
          )}
        </p>
      </div>

      {error ? (
        <div className="mb-4 rounded-2xl border border-red-400/25 bg-red-500/[0.06] px-4 py-3 text-sm text-red-300">
          Could not load jobs: {error}
        </div>
      ) : null}

      <div className="space-y-4">
        <AnimatePresence initial={false}>
          {visible.map((job: Job) => (
            <motion.div
              key={job.id}
              layout
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.98 }}
              transition={{ duration: 0.2 }}
            >
              <JobCard
                job={job}
                downloadDir={runtime?.download_dir ?? null}
                onCancel={(id) => void onCancel(id)}
                onRemove={(id) => void onRemove(id)}
                onRetry={(item) => void onRetry(item)}
              />
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      {!visible.length && !loading ? (
        <div className="relative overflow-hidden rounded-3xl border border-dashed border-white/12 bg-white/[0.015] px-6 py-14 text-center">
          <span className="mx-auto grid size-12 place-items-center rounded-2xl border border-white/10 bg-white/[0.04]">
            <Inbox className="size-5 text-zinc-400" />
          </span>
          <h2 className="mt-4 font-display text-lg font-semibold">
            {filter === 'failed' ? 'No failed jobs' : filter === 'active' ? 'Queue is clear' : 'No jobs yet'}
          </h2>
          <p className="mx-auto mt-1 max-w-sm text-sm text-zinc-500">
            {filter === 'all'
              ? 'Paste a link in the cockpit and start a download — progress will stream in here.'
              : 'Try another filter, or start a new download.'}
          </p>
          <div className="mt-5 flex justify-center gap-2">
            <Button asChild size="sm" className="gap-1.5">
              <Link to="/">
                Open cockpit
                <ArrowRight className="size-3.5" />
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link to="/library">Browse library</Link>
            </Button>
          </div>
        </div>
      ) : null}

      {busyId ? (
        <Badge variant="outline" className="fixed bottom-4 right-4 z-50 gap-1.5 border-white/10 bg-[#0b0b12]/90 py-1.5 backdrop-blur">
          <Loader2 className="size-3 animate-spin" />
          Working…
        </Badge>
      ) : null}
    </>
  );
}
