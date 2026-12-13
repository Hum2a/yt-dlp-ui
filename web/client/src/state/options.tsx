import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';

import { defaultDownloadOptions, type DownloadOptionsState } from '@/lib/downloadOptions';

const STORAGE_KEY = 'ytdlp-ui:options:v2';

type OptionsContextValue = {
  options: DownloadOptionsState;
  setOptions: (next: DownloadOptionsState) => void;
  reset: () => void;
};

const OptionsContext = createContext<OptionsContextValue | null>(null);

function loadInitial(): DownloadOptionsState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<DownloadOptionsState>;
      return { ...defaultDownloadOptions(), ...parsed };
    }
  } catch {
    /* corrupted storage is ignored */
  }
  return defaultDownloadOptions();
}

export function OptionsProvider({ children }: { children: ReactNode }) {
  const [options, setOptions] = useState<DownloadOptionsState>(loadInitial);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(options));
    } catch {
      /* storage might be unavailable */
    }
  }, [options]);

  const value = useMemo<OptionsContextValue>(
    () => ({ options, setOptions, reset: () => setOptions(defaultDownloadOptions()) }),
    [options],
  );

  return <OptionsContext.Provider value={value}>{children}</OptionsContext.Provider>;
}

export function useOptions(): OptionsContextValue {
  const ctx = useContext(OptionsContext);
  if (!ctx) {
    throw new Error('useOptions must be used inside <OptionsProvider>');
  }
  return ctx;
}
