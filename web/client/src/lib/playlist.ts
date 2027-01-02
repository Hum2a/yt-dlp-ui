import { extractYoutubeVideoId } from './youtube';

export type PlaylistDetectionReason =
  | 'youtube_playlist'
  | 'query_list'
  | 'soundcloud_set'
  | 'bandcamp_album'
  | 'vimeo_collection'
  | 'path_playlist';

export type PlaylistLinkInfo = {
  url: string;
  isPlaylist: boolean;
  hasVideoId: boolean;
  videoId: string | null;
  playlistId: string | null;
  reason: PlaylistDetectionReason | null;
};

const YOUTUBE_HOST_RE = /^(?:[\w-]+\.)*(?:youtube\.com|youtu\.be)$/i;
const SOUNDCLOUD_HOST_RE = /^(?:[\w-]+\.)*soundcloud\.com$/i;
const BANDCAMP_HOST_RE = /^(?:[\w-]+\.)*bandcamp\.com$/i;
const VIMEO_HOST_RE = /^(?:[\w-]+\.)*vimeo\.com$/i;

/**
 * Detect whether a URL points to a playlist (or a video opened inside one).
 * Returns metadata about whether a specific single video is also referenced.
 */
export function detectPlaylistLink(rawUrl: string): PlaylistLinkInfo {
  const url = rawUrl.trim();
  const base: PlaylistLinkInfo = {
    url,
    isPlaylist: false,
    hasVideoId: false,
    videoId: null,
    playlistId: null,
    reason: null,
  };

  if (!url) return base;

  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return base;
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return base;
  }

  const host = parsed.hostname.toLowerCase();
  const path = parsed.pathname.toLowerCase();
  const listParam = parsed.searchParams.get('list')?.trim() || null;

  if (YOUTUBE_HOST_RE.test(host)) {
    const videoId = extractYoutubeVideoId(url);
    if (listParam) {
      return {
        url,
        isPlaylist: true,
        hasVideoId: Boolean(videoId),
        videoId,
        playlistId: listParam,
        reason: 'youtube_playlist',
      };
    }
    if (/^\/playlist\/?$/.test(path)) {
      return {
        url,
        isPlaylist: true,
        hasVideoId: false,
        videoId: null,
        playlistId: listParam,
        reason: 'youtube_playlist',
      };
    }
    return {
      ...base,
      hasVideoId: Boolean(videoId),
      videoId,
    };
  }

  if (SOUNDCLOUD_HOST_RE.test(host) && /\/sets\/[^/]+/i.test(parsed.pathname)) {
    return { ...base, isPlaylist: true, reason: 'soundcloud_set' };
  }

  if (BANDCAMP_HOST_RE.test(host) && /^\/album\/[^/]+/i.test(parsed.pathname)) {
    return { ...base, isPlaylist: true, reason: 'bandcamp_album' };
  }

  if (VIMEO_HOST_RE.test(host) && /^\/(?:showcase|album)\/[^/]+/i.test(parsed.pathname)) {
    return { ...base, isPlaylist: true, reason: 'vimeo_collection' };
  }

  if (listParam) {
    return { ...base, isPlaylist: true, playlistId: listParam, reason: 'query_list' };
  }

  if (/(?:^|\/)playlists?(?:\/|$)/.test(path)) {
    return { ...base, isPlaylist: true, reason: 'path_playlist' };
  }

  return base;
}

/** Return detection records for all URLs in the list that look like playlists. */
export function findPlaylistLinks(urls: string[]): PlaylistLinkInfo[] {
  return urls.map(detectPlaylistLink).filter((info) => info.isPlaylist);
}

/**
 * Convert an array of 1-based playlist indices into yt-dlp's compact
 * `playlist_items` syntax, e.g. `[1, 2, 3, 5, 7, 8]` -> `"1-3,5,7-8"`.
 */
export function formatPlaylistItems(indices: number[]): string {
  const unique = Array.from(
    new Set(indices.filter((n) => Number.isInteger(n) && n >= 1)),
  ).sort((a, b) => a - b);

  if (!unique.length) return '';

  const ranges: string[] = [];
  let start = unique[0];
  let end = unique[0];

  for (let i = 1; i < unique.length; i += 1) {
    const current = unique[i];
    if (current === end + 1) {
      end = current;
    } else {
      ranges.push(start === end ? String(start) : `${start}-${end}`);
      start = current;
      end = current;
    }
  }
  ranges.push(start === end ? String(start) : `${start}-${end}`);
  return ranges.join(',');
}
