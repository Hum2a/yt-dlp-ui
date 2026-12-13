import { useEffect, useState } from 'react';

import { fetchRuntime } from '@/api/client';
import type { RuntimeInfo } from '@/api/client';

export function useRuntime() {
  const [runtime, setRuntime] = useState<RuntimeInfo | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void fetchRuntime(controller.signal).then(setRuntime);
    return () => controller.abort();
  }, []);

  return runtime;
}
