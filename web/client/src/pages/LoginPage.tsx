import { motion } from 'motion/react';
import { Eye, EyeOff, Loader2, LockKeyhole, ShieldCheck, User } from 'lucide-react';
import { useState, type FormEvent } from 'react';

import { postLogin } from '@/api/client';
import { AuroraBackground } from '@/components/bits/aurora-background';
import { BorderBeam } from '@/components/bits/border-beam';
import { DownloadIcon } from '@/components/bits/animated-icons';
import { ShimmerButton } from '@/components/bits/shimmer-button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

export function LoginPage({ onSuccess }: { onSuccess: (user: string | null) => void }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!username.trim() || !password) {
      setError('Enter both your username and password.');
      return;
    }

    setLoading(true);
    try {
      const result = await postLogin(username.trim(), password);
      onSuccess(result.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign-in failed.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <AuroraBackground />
      <div className="relative flex min-h-dvh items-center justify-center p-4">
        <motion.div
          initial={{ opacity: 0, y: 16, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
          className="relative w-full max-w-md overflow-hidden rounded-3xl border border-white/10 bg-[#0d0d15]/80 p-6 shadow-[0_30px_90px_-30px_rgba(0,0,0,0.9)] backdrop-blur-2xl sm:p-8"
        >
          <BorderBeam duration={12} colorFrom="#8b5cf6" colorTo="#22d3ee" />

          <div className="mb-6 flex flex-col items-center text-center">
            <div className="relative mb-4 grid size-12 place-items-center rounded-2xl bg-[linear-gradient(135deg,#8b5cf6,#4f46e5_50%,#06b6d4)] text-white shadow-[0_10px_30px_-8px_rgba(124,58,237,0.85)]">
              <DownloadIcon className="size-6" />
              <span className="absolute -right-0.5 -top-0.5 size-2.5 rounded-full bg-emerald-400 ring-2 ring-[#0d0d15]" />
            </div>
            <h1 className="font-display text-2xl font-semibold tracking-tight text-white">
              yt-dlp <span className="text-zinc-500">studio</span>
            </h1>
            <p className="mt-1.5 text-xs text-zinc-400">
              Sign in to access your local download cockpit.
            </p>
          </div>

          <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="login-username" className="text-xs text-zinc-300">
                Username
              </Label>
              <div className="relative">
                <User className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-500" />
                <Input
                  id="login-username"
                  name="username"
                  type="text"
                  autoComplete="username"
                  autoFocus
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Enter username"
                  className="h-10 border-white/10 bg-black/30 pl-9 text-sm placeholder:text-zinc-600 focus-visible:ring-violet-400/50"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="login-password" className="text-xs text-zinc-300">
                Password
              </Label>
              <div className="relative">
                <LockKeyhole className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-500" />
                <Input
                  id="login-password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  className="h-10 border-white/10 bg-black/30 pl-9 pr-10 text-sm placeholder:text-zinc-600 focus-visible:ring-violet-400/50"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-zinc-500 transition-colors hover:text-zinc-200"
                >
                  {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </div>

            {error ? (
              <motion.p
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                className="rounded-xl border border-red-400/25 bg-red-500/[0.08] px-3 py-2 text-xs text-red-300"
                role="alert"
              >
                {error}
              </motion.p>
            ) : null}

            <ShimmerButton
              type="submit"
              disabled={loading}
              className="mt-1 flex h-10 w-full items-center justify-center gap-2 text-xs font-medium"
            >
              {loading ? <Loader2 className="size-4 animate-spin" /> : <LockKeyhole className="size-4" />}
              {loading ? 'Signing in…' : 'Sign in'}
            </ShimmerButton>
          </form>

          <p className="mt-5 flex items-center justify-center gap-1.5 text-[11px] text-zinc-500">
            <ShieldCheck className="size-3.5 text-emerald-400" />
            Protected by an HttpOnly signed session cookie
          </p>
        </motion.div>
      </div>
    </>
  );
}
