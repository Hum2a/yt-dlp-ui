import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  formatBytes,
  formatCount,
  formatDuration,
  formatRelative,
  formatSpeed,
  formatUploadDate,
  hostOf,
} from './format';

describe('formatDuration', () => {
  it('shows a dash for missing or broken values', () => {
    expect(formatDuration(null)).toBe('—');
    expect(formatDuration(undefined)).toBe('—');
    expect(formatDuration(Number.NaN)).toBe('—');
  });

  it('formats minutes and seconds below an hour', () => {
    expect(formatDuration(0)).toBe('0:00');
    expect(formatDuration(9)).toBe('0:09');
    expect(formatDuration(59)).toBe('0:59');
    expect(formatDuration(60)).toBe('1:00');
    expect(formatDuration(3599)).toBe('59:59');
  });

  it('adds hours for an hour or more', () => {
    expect(formatDuration(3600)).toBe('1:00:00');
    expect(formatDuration(3661)).toBe('1:01:01');
    expect(formatDuration(7322)).toBe('2:02:02');
  });

  it('rounds to the nearest second and never goes negative', () => {
    expect(formatDuration(59.6)).toBe('1:00');
    expect(formatDuration(0.4)).toBe('0:00');
    expect(formatDuration(-30)).toBe('0:00');
  });
});

describe('formatBytes', () => {
  it('shows 0 B for missing, zero or negative values', () => {
    expect(formatBytes(null)).toBe('0 B');
    expect(formatBytes(undefined)).toBe('0 B');
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(-1024)).toBe('0 B');
    expect(formatBytes(Number.NaN)).toBe('0 B');
  });

  it('keeps whole bytes below 1 KiB', () => {
    expect(formatBytes(1)).toBe('1 B');
    expect(formatBytes(999)).toBe('999 B');
    expect(formatBytes(1023)).toBe('1023 B');
  });

  it('switches to KB at 1024 and keeps one decimal under ten', () => {
    expect(formatBytes(1024)).toBe('1.0 KB');
    expect(formatBytes(1536)).toBe('1.5 KB');
    expect(formatBytes(10 * 1024)).toBe('10 KB');
    expect(formatBytes(1023 * 1024)).toBe('1023 KB');
  });

  it('walks up through MB, GB and TB', () => {
    expect(formatBytes(1024 ** 2)).toBe('1.0 MB');
    expect(formatBytes(1024 ** 3)).toBe('1.0 GB');
    expect(formatBytes(1024 ** 4)).toBe('1.0 TB');
    expect(formatBytes(1024 ** 5)).toBe('1024 TB');
  });
});

describe('formatCount', () => {
  it('shows a dash for missing or zero counts', () => {
    expect(formatCount(null)).toBe('—');
    expect(formatCount(undefined)).toBe('—');
    expect(formatCount(0)).toBe('—');
  });

  it('leaves counts below a thousand alone', () => {
    expect(formatCount(1)).toBe('1');
    expect(formatCount(999)).toBe('999');
  });

  it('abbreviates thousands, millions and billions', () => {
    expect(formatCount(1000)).toBe('1.0K');
    expect(formatCount(1500)).toBe('1.5K');
    expect(formatCount(999_999)).toBe('1000.0K');
    expect(formatCount(1_000_000)).toBe('1.0M');
    expect(formatCount(2_500_000)).toBe('2.5M');
    expect(formatCount(1_000_000_000)).toBe('1.0B');
  });
});

describe('formatUploadDate', () => {
  it('shows a dash for missing or malformed values', () => {
    expect(formatUploadDate(null)).toBe('—');
    expect(formatUploadDate(undefined)).toBe('—');
    expect(formatUploadDate('')).toBe('—');
    expect(formatUploadDate('2024')).toBe('—');
    expect(formatUploadDate('2024-01-02')).toBe('—');
    expect(formatUploadDate('20241301')).toBe('—');
    expect(formatUploadDate('abcd0102')).toBe('—');
  });

  it('formats a yt-dlp YYYYMMDD stamp', () => {
    const formatted = formatUploadDate('20240102');

    expect(formatted).not.toBe('—');
    expect(formatted).toContain('2024');
  });
});

describe('formatRelative', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-01-01T12:00:00Z'));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  const now = Date.parse('2026-01-01T12:00:00Z') / 1000;

  it('shows a dash for missing timestamps', () => {
    expect(formatRelative(null)).toBe('—');
    expect(formatRelative(undefined)).toBe('—');
    expect(formatRelative(0)).toBe('—');
  });

  it('describes recent, minute, hour and day deltas', () => {
    expect(formatRelative(now - 5)).toBe('just now');
    expect(formatRelative(now - 59)).toBe('just now');
    expect(formatRelative(now - 60)).toBe('1m ago');
    expect(formatRelative(now - 90)).toBe('1m ago');
    expect(formatRelative(now - 3600)).toBe('1h ago');
    expect(formatRelative(now - 86_400)).toBe('1d ago');
    expect(formatRelative(now - 3 * 86_400)).toBe('3d ago');
  });

  it('treats a future timestamp as just now', () => {
    expect(formatRelative(now + 600)).toBe('just now');
  });
});

describe('formatSpeed', () => {
  it('shows a dash without a speed', () => {
    expect(formatSpeed(null)).toBe('—');
    expect(formatSpeed(undefined)).toBe('—');
    expect(formatSpeed(0)).toBe('—');
  });

  it('reuses the byte formatter and adds /s', () => {
    expect(formatSpeed(512)).toBe('512 B/s');
    expect(formatSpeed(2048)).toBe('2.0 KB/s');
    expect(formatSpeed(1024 ** 2 * 1.5)).toBe('1.5 MB/s');
  });
});

describe('hostOf', () => {
  it('strips the scheme, www and the path', () => {
    expect(hostOf('https://www.youtube.com/watch?v=abc')).toBe('youtube.com');
    expect(hostOf('https://music.youtube.com/playlist?list=x')).toBe('music.youtube.com');
    expect(hostOf('http://sub.example.com:8080/a/b')).toBe('sub.example.com');
    expect(hostOf('https://www.example.com')).toBe('example.com');
  });

  it('returns the input when it cannot be parsed', () => {
    expect(hostOf('not a url')).toBe('not a url');
    expect(hostOf('example.com/path')).toBe('example.com/path');
    expect(hostOf('')).toBe('');
  });
});
