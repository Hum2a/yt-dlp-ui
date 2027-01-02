import {
  Activity,
  BookOpen,
  ChevronRight,
  Folder,
  Gauge,
  KeyRound,
  LogOut,
  Menu,
  Settings2,
  Subtitles,
  Terminal,
  Volume2,
  Wifi,
} from 'lucide-react';
import { motion } from 'motion/react';
import { useState } from 'react';
import type { ComponentType } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';

import { AuroraBackground } from '@/components/bits/aurora-background';
import { DownloadIcon, SparkleIcon } from '@/components/bits/animated-icons';
import { Badge } from '@/components/ui/badge';
import { Button, buttonVariants } from '@/components/ui/button';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Separator } from '@/components/ui/separator';
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '@/components/ui/sheet';
import { useApiStatus } from '@/hooks/useApiStatus';
import { useRuntime } from '@/hooks/useRuntime';
import { cn } from '@/lib/utils';

type NavItem = {
  to: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
};

const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: 'Studio',
    items: [
      { to: '/', label: 'Download', icon: DownloadIcon },
      { to: '/jobs', label: 'Jobs', icon: Activity },
      { to: '/library', label: 'Library', icon: Folder },
    ],
  },
  {
    title: 'Power tools',
    items: [
      { to: '/terminal', label: 'CLI', icon: Terminal },
      { to: '/tokens', label: 'MCP tokens', icon: KeyRound },
      { to: '/faq', label: 'CLI reference', icon: BookOpen },
    ],
  },
  {
    title: 'Options',
    items: [
      { to: '/formats', label: 'Formats', icon: Gauge },
      { to: '/subtitles', label: 'Subtitles', icon: Subtitles },
      { to: '/audio', label: 'Audio', icon: Volume2 },
      { to: '/network', label: 'Network', icon: Wifi },
      { to: '/advanced', label: 'Advanced', icon: Settings2 },
    ],
  },
];

function Emblem() {
  return (
    <div className="relative grid size-9 place-items-center rounded-xl bg-[linear-gradient(135deg,#8b5cf6,#4f46e5_50%,#06b6d4)] text-white shadow-[0_6px_24px_-8px_rgba(124,58,237,0.9)]">
      <DownloadIcon className="size-5" />
      <span className="absolute -right-0.5 -top-0.5 size-2 rounded-full bg-emerald-400 ring-2 ring-[#08080c]" />
    </div>
  );
}

function NavList({ onNavigate, layoutKey = 'desktop' }: { onNavigate?: () => void; layoutKey?: string }) {
  const { pathname } = useLocation();

  return (
    <div className="space-y-6">
      {NAV_GROUPS.map((group) => (
        <div key={group.title}>
          <p className="mb-2 px-3 text-[0.65rem] font-semibold uppercase tracking-[0.14em] text-zinc-500">
            {group.title}
          </p>
          <nav className="space-y-1" aria-label={group.title}>
            {group.items.map(({ to, label, icon: Icon }) => {
              const active = to === '/' ? pathname === '/' : pathname.startsWith(to);
              return (
                <NavLink
                  key={to}
                  to={to}
                  end={to === '/'}
                  onClick={onNavigate}
                  className={cn(
                    'group relative flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition-colors',
                    active ? 'text-white' : 'text-zinc-400 hover:text-white',
                  )}
                >
                  {active ? (
                    <motion.span
                      layoutId={`sidebar-active-${layoutKey}`}
                      className="absolute inset-0 rounded-xl border border-white/10 bg-white/[0.06]"
                      transition={{ type: 'spring', stiffness: 380, damping: 32 }}
                    />
                  ) : (
                    <span className="absolute inset-0 rounded-xl bg-white/[0.03] opacity-0 transition-opacity group-hover:opacity-100" />
                  )}
                  {active ? (
                    <span className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-full bg-[linear-gradient(180deg,#a78bfa,#22d3ee)]" />
                  ) : null}
                  <Icon
                    className={cn(
                      'relative size-4 transition-transform duration-200 group-hover:scale-110',
                      active ? 'text-violet-300' : 'text-zinc-500 group-hover:text-zinc-300',
                    )}
                  />
                  <span className="relative flex-1">{label}</span>
                  {active ? <ChevronRight className="relative size-3.5 text-white/40" /> : null}
                </NavLink>
              );
            })}
          </nav>
        </div>
      ))}
    </div>
  );
}

function EngineStatus() {
  const runtime = useRuntime();

  if (!runtime) {
    return (
      <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-3 text-xs text-zinc-500">
        Connecting to engine…
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-white/10 bg-white/[0.03] p-3">
      <div className="flex items-center gap-2 text-xs font-medium text-zinc-200">
        <SparkleIcon className="size-4 text-violet-300" />
        yt-dlp {runtime.engine.version ?? 'unknown'}
      </div>
      <div className="mt-2 space-y-1.5 text-[11px] text-zinc-500">
        <div className="flex items-center justify-between gap-2">
          <span>Engine</span>
          <span className="text-zinc-300 capitalize">{runtime.engine.source}</span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span>FFmpeg</span>
          <span className={runtime.ffmpeg.available ? 'text-emerald-400' : 'text-amber-400'}>
            {runtime.ffmpeg.available ? 'ready' : 'missing'}
          </span>
        </div>
      </div>
    </div>
  );
}

function ApiBadge({ reachable }: { reachable: boolean | null }) {
  if (reachable === null) {
    return (
      <Badge variant="outline" className="shrink-0 gap-1.5 font-normal">
        <span className="size-1.5 rounded-full bg-zinc-500" />
        Connecting
      </Badge>
    );
  }
  return (
    <Badge
      variant={reachable ? 'success' : 'warning'}
      className="shrink-0 gap-1.5 font-normal"
      title="GET /api/health"
    >
      <span
        className={cn(
          'size-1.5 rounded-full',
          reachable ? 'bg-emerald-400 animate-pulse-dot' : 'bg-amber-400',
        )}
      />
      {reachable ? 'API live' : 'API offline'}
    </Badge>
  );
}

export function Layout({
  authEnabled = false,
  authUser = null,
  onLogout,
}: {
  authEnabled?: boolean;
  authUser?: string | null;
  onLogout?: () => void;
} = {}) {
  const api = useApiStatus();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <>
      <AuroraBackground />
      <div className="flex min-h-dvh flex-col">
        <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-[#08080c]/70 backdrop-blur-xl md:hidden">
          <div className="flex h-14 items-center justify-between gap-3 px-4">
            <div className="flex items-center gap-3">
              <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
                <SheetTrigger asChild>
                  <Button variant="outline" size="icon" aria-label="Open menu">
                    <Menu className="size-4" />
                  </Button>
                </SheetTrigger>
                <SheetContent side="left" className="w-72 border-white/10 bg-[#0b0b11] p-4">
                  <SheetHeader>
                    <SheetTitle className="flex items-center gap-3 text-left">
                      <Emblem />
                      <span>
                        yt-dlp <span className="text-zinc-500">studio</span>
                      </span>
                    </SheetTitle>
                  </SheetHeader>
                  <Separator className="my-4 bg-white/10" />
                  <div className="h-[calc(100dvh-10rem)] overflow-y-auto pb-6">
                    <NavList layoutKey="mobile" onNavigate={() => setMobileOpen(false)} />
                    <div className="mt-6">
                      <EngineStatus />
                    </div>
                  </div>
                </SheetContent>
              </Sheet>
              <NavLink to="/" className="flex items-center gap-2.5">
                <Emblem />
                <span className="text-sm font-semibold tracking-tight">
                  yt-dlp <span className="text-zinc-500">studio</span>
                </span>
              </NavLink>
            </div>
            <ApiBadge reachable={api} />
          </div>
        </header>

        <div className="flex min-h-0 flex-1">
          <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r border-white/[0.06] bg-[#0a0a10]/60 backdrop-blur-xl md:flex">
            <div className="flex h-16 items-center px-5">
              <NavLink to="/" className="flex items-center gap-3">
                <Emblem />
                <span className="leading-tight">
                  <span className="block text-sm font-semibold tracking-tight">yt-dlp studio</span>
                  <span className="block text-[10px] uppercase tracking-[0.18em] text-zinc-500">
                    download cockpit
                  </span>
                </span>
              </NavLink>
            </div>
            <Separator className="bg-white/[0.06]" />
            <ScrollArea className="min-h-0 flex-1">
              <div className="px-3 py-5">
                <NavList />
              </div>
            </ScrollArea>
            <div className="space-y-3 border-t border-white/[0.06] p-3">
              <EngineStatus />
              <a
                className={cn(buttonVariants({ variant: 'ghost', size: 'sm' }), 'w-full justify-start text-zinc-500')}
                href="https://github.com/yt-dlp/yt-dlp"
                target="_blank"
                rel="noreferrer"
              >
                <BookOpen className="size-3.5" />
                yt-dlp docs
                <ChevronRight className="ml-auto size-3.5" />
              </a>
              {authEnabled && onLogout ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={onLogout}
                  className="w-full justify-start text-zinc-400 hover:text-white"
                >
                  <LogOut className="size-3.5" />
                  <span className="truncate">Sign out{authUser ? ` (${authUser})` : ''}</span>
                </Button>
              ) : null}
            </div>
          </aside>

          <div className="min-w-0 flex-1">
            <div className="hidden h-16 items-center justify-between gap-4 border-b border-white/[0.06] px-6 md:flex lg:px-10">
              <p className="text-xs text-zinc-500">
                Paste a link. Pick a format. Let the engine do the rest.
              </p>
              <div className="flex items-center gap-2">
                <Badge variant="outline" className="gap-1.5 border-white/10 font-normal text-zinc-400">
                  <span className="size-1.5 rounded-full bg-violet-400" />
                  v0.2
                </Badge>
                <ApiBadge reachable={api} />
              </div>
            </div>

            <main>
              <div className="mx-auto max-w-6xl px-4 py-6 md:px-6 md:py-8 lg:px-10">
                <Outlet />
              </div>
            </main>

            <footer className="border-t border-white/[0.06] px-6 py-5 text-center text-xs text-zinc-500">
              Built on yt-dlp. Files stay on your machine. Respect creators and local law.
            </footer>
          </div>
        </div>
      </div>
    </>
  );
}
