/** API client for the yt-dlp web server. */

function apiBase(): string {
  const raw = import.meta.env.VITE_API_BASE_URL;
  if (typeof raw === 'string' && raw.trim()) {
    return raw.trim().replace(/\/$/, '');
  }
  return '';
}

const API_PREFIX = `${apiBase()}/api`;

function detailMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) =>
        typeof item === 'object' && item && 'msg' in item ? String((item as { msg: unknown }).msg) : '',
      )
      .filter(Boolean);
    if (parts.length) return parts.join('; ');
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_PREFIX}${path}`, {
    credentials: 'include',
    ...init,
    headers: {
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  });
  const data = (await res.json().catch(() => ({}))) as T & { detail?: unknown };
  if (!res.ok) {
    throw new Error(detailMessage(data.detail, res.statusText || 'Request failed'));
  }
  return data as T;
}

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------

export type AuthStatus = {
  ok: boolean;
  auth_enabled: boolean;
  authenticated: boolean;
  user: string | null;
};

export async function fetchAuthStatus(signal?: AbortSignal): Promise<AuthStatus> {
  return request<AuthStatus>('/auth/status', { signal });
}

export async function postLogin(username: string, password: string): Promise<{ ok: boolean; user: string | null }> {
  return request<{ ok: boolean; user: string | null }>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
}

export async function postLogout(): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>('/auth/logout', { method: 'POST' });
}

// ---------------------------------------------------------------------------
// Health / runtime
// ---------------------------------------------------------------------------

export type EngineInfo = {
  source: 'bundled' | 'installed';
  version: string | null;
  bundled_version: string | null;
  installed_version: string | null;
  mode: string;
};

export type RuntimeInfo = {
  ok: boolean;
  engine: EngineInfo;
  ffmpeg: { available: boolean; path: string | null; version: string | null };
  download_dir: string;
  platform: string;
  python: string;
};

export type ApiHealth = {
  ok: boolean;
  version: string;
  engine: EngineInfo;
  ffmpeg: RuntimeInfo['ffmpeg'];
};

export async function fetchHealth(signal?: AbortSignal): Promise<ApiHealth | null> {
  try {
    const data = await request<ApiHealth>('/health', { signal });
    return data.ok ? data : null;
  } catch {
    return null;
  }
}

export async function fetchRuntime(signal?: AbortSignal): Promise<RuntimeInfo | null> {
  try {
    return await request<RuntimeInfo>('/runtime', { signal });
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Preview
// ---------------------------------------------------------------------------

export type PreviewFormat = {
  format_id: string | null;
  ext: string | null;
  height: number | null;
  fps: number | null;
  vcodec: string | null;
  acodec: string | null;
  filesize: number | null;
  tbr: number | null;
  abr: number | null;
  format_note: string | null;
  protocol: string | null;
  resolution: string | null;
};

export type PreviewThumb = {
  url: string;
  width: number | null;
  height: number | null;
  preference: number | null;
};

export type PreviewEntry = {
  index: number;
  id: string | null;
  title: string | null;
  duration: number | null;
  url: string | null;
  uploader: string | null;
  thumbnails: PreviewThumb[];
};

export type VideoPreview = {
  ok: true;
  kind: 'video';
  url: string;
  id: string | null;
  title: string | null;
  uploader: string | null;
  duration: number | null;
  view_count: number | null;
  like_count: number | null;
  upload_date: string | null;
  live_status: string | null;
  description: string;
  webpage_url: string;
  thumbnail: string | null;
  thumbnails: PreviewThumb[];
  format_count: number;
  formats: PreviewFormat[];
  subtitles: string[];
  automatic_captions: string[];
};

export type PlaylistPreview = {
  ok: true;
  kind: 'playlist';
  url: string;
  id: string | null;
  title: string | null;
  uploader: string | null;
  description: string;
  webpage_url: string;
  thumbnail: string | null;
  item_count: number;
  entries: PreviewEntry[];
  entries_truncated: boolean;
};

export type ErrorPreview = {
  ok: false;
  kind: 'error';
  url: string;
  error: string;
};

export type PreviewItem = VideoPreview | PlaylistPreview | ErrorPreview;

export async function postPreview(body: { urls: string[] }, signal?: AbortSignal): Promise<PreviewItem[]> {
  const data = await request<{ ok: boolean; items: PreviewItem[] }>('/preview', {
    method: 'POST',
    body: JSON.stringify(body),
    signal,
  });
  return data.items;
}

// ---------------------------------------------------------------------------
// Jobs
// ---------------------------------------------------------------------------

export type JobFile = {
  name: string;
  relpath: string;
  size: number;
  mtime: number;
  ext: string;
  kind: 'audio' | 'video' | 'other';
};

export type Job = {
  id: string;
  urls: string[];
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  stage: string;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
  percent: number;
  downloaded_bytes: number;
  total_bytes: number | null;
  speed: number | null;
  eta: number | null;
  title: string | null;
  current_title: string | null;
  current_filename: string | null;
  playlist_index: number | null;
  playlist_count: number | null;
  error: string | null;
  files: JobFile[];
  options?: Record<string, unknown>;
  logs?: string[];
};

export type DownloadStartResponse = {
  ok: boolean;
  accepted: boolean;
  job: Job;
  url_count: number;
  output_dir: string;
  log_file: string;
  message: string;
};

export async function postDownload(body: {
  urls: string[];
  options?: Record<string, unknown>;
}): Promise<DownloadStartResponse> {
  return request<DownloadStartResponse>('/download', {
    method: 'POST',
    body: JSON.stringify({ urls: body.urls, options: body.options ?? {} }),
  });
}

export async function fetchJobs(): Promise<Job[]> {
  const data = await request<{ ok: boolean; jobs: Job[] }>('/jobs');
  return data.jobs;
}

export async function fetchJob(jobId: string): Promise<Job> {
  const data = await request<{ ok: boolean; job: Job }>(`/jobs/${jobId}`);
  return data.job;
}

export async function cancelJob(jobId: string): Promise<Job> {
  const data = await request<{ ok: boolean; job: Job }>(`/jobs/${jobId}/cancel`, { method: 'POST' });
  return data.job;
}

export async function deleteJob(jobId: string): Promise<void> {
  await request(`/jobs/${jobId}`, { method: 'DELETE' });
}

// ---------------------------------------------------------------------------
// Files
// ---------------------------------------------------------------------------

export type FileEntry = JobFile;

export type FilesResponse = {
  ok: boolean;
  dir: string;
  count: number;
  total_size: number;
  files: FileEntry[];
};

export async function fetchFiles(): Promise<FilesResponse> {
  return request<FilesResponse>('/files');
}

export async function deleteFile(relpath: string): Promise<void> {
  await request(`/files?path=${encodeURIComponent(relpath)}`, { method: 'DELETE' });
}

export function fileDownloadUrl(relpath: string): string {
  return `${API_PREFIX}/files/download?path=${encodeURIComponent(relpath)}`;
}

// ---------------------------------------------------------------------------
// Terminal
// ---------------------------------------------------------------------------

export type TerminalRunResponse = {
  returncode: number;
  stdout: string;
  stderr: string;
  truncated: boolean;
  argv_display: string[];
};

export async function postTerminalRun(line: string): Promise<TerminalRunResponse> {
  return request<TerminalRunResponse>('/terminal/run', {
    method: 'POST',
    body: JSON.stringify({ line }),
  });
}

// ---------------------------------------------------------------------------
// MCP tokens
// ---------------------------------------------------------------------------

export type McpTokenEntry = {
  agent: string;
  scopes: string[];
  has_saved_token?: boolean;
};

export type McpTokenListResponse = {
  ok: boolean;
  endpoint: string;
  tokens: McpTokenEntry[];
};

export type McpTokenCreateResponse = {
  ok: boolean;
  action: 'created' | 'rotated';
  agent: string;
  scopes: string[];
  token: string;
  endpoint: string;
};

export async function fetchMcpTokens(): Promise<McpTokenListResponse> {
  return request<McpTokenListResponse>('/mcp/tokens');
}

export async function fetchMcpTokenSecret(
  agent: string,
): Promise<{ ok: boolean; agent: string; token: string; endpoint: string }> {
  return request(`/mcp/tokens/${encodeURIComponent(agent)}/secret`);
}

export async function createMcpToken(body: {
  agent: string;
  scopes: string[];
}): Promise<McpTokenCreateResponse> {
  return request<McpTokenCreateResponse>('/mcp/tokens', {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

export async function revokeMcpToken(agent: string): Promise<void> {
  await request(`/mcp/tokens/${encodeURIComponent(agent)}`, { method: 'DELETE' });
}
