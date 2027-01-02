import { useCallback, useEffect, useState } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { fetchAuthStatus, postLogout, type AuthStatus } from './api/client';
import { Layout } from './components/Layout';
import { AdvancedPage } from './pages/AdvancedPage';
import { AudioPage } from './pages/AudioPage';
import { FeaturesFaqPage } from './pages/FeaturesFaqPage';
import { FormatsPage } from './pages/FormatsPage';
import { HomePage } from './pages/HomePage';
import { JobsPage } from './pages/JobsPage';
import { LibraryPage } from './pages/LibraryPage';
import { LoginPage } from './pages/LoginPage';
import { McpTokensPage } from './pages/McpTokensPage';
import { NetworkPage } from './pages/NetworkPage';
import { SubtitlesPage } from './pages/SubtitlesPage';
import { TerminalPage } from './pages/TerminalPage';

export default function App() {
  const [auth, setAuth] = useState<AuthStatus | null>(null);

  const checkAuth = useCallback(async () => {
    try {
      const status = await fetchAuthStatus();
      setAuth(status);
    } catch {
      // If the API is momentarily unreachable, let the app shell render so
      // its offline status badge and retry flows remain visible.
      setAuth({ ok: false, auth_enabled: false, authenticated: true, user: null });
    }
  }, []);

  useEffect(() => {
    void checkAuth();
  }, [checkAuth]);

  const handleLogout = useCallback(async () => {
    try {
      await postLogout();
    } finally {
      setAuth((prev) =>
        prev ? { ...prev, authenticated: false, user: null } : prev,
      );
    }
  }, []);

  if (auth === null) {
    return (
      <div className="grid min-h-dvh place-items-center bg-[#08080c] text-xs text-zinc-500">
        Connecting…
      </div>
    );
  }

  if (auth.auth_enabled && !auth.authenticated) {
    return (
      <LoginPage
        onSuccess={(user) =>
          setAuth({ ok: true, auth_enabled: true, authenticated: true, user })
        }
      />
    );
  }

  return (
    <Routes>
      <Route
        element={
          <Layout
            authEnabled={auth.auth_enabled}
            authUser={auth.user}
            onLogout={() => void handleLogout()}
          />
        }
      >
        <Route index element={<HomePage />} />
        <Route path="jobs" element={<JobsPage />} />
        <Route path="library" element={<LibraryPage />} />
        <Route path="terminal" element={<TerminalPage />} />
        <Route path="tokens" element={<McpTokensPage />} />
        <Route path="faq" element={<FeaturesFaqPage />} />
        <Route path="formats" element={<FormatsPage />} />
        <Route path="subtitles" element={<SubtitlesPage />} />
        <Route path="audio" element={<AudioPage />} />
        <Route path="network" element={<NetworkPage />} />
        <Route path="advanced" element={<AdvancedPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
