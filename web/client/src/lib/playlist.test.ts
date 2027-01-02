import { describe, expect, it } from 'vitest';

import { detectPlaylistLink, findPlaylistLinks, formatPlaylistItems } from './playlist';

const VID = 'dQw4w9WgXcQ';
const LIST = 'PL1234567890abcdef';

describe('detectPlaylistLink', () => {
  it('detects a YouTube watch URL that includes a playlist', () => {
    const info = detectPlaylistLink(`https://www.youtube.com/watch?v=${VID}&list=${LIST}`);
    expect(info.isPlaylist).toBe(true);
    expect(info.hasVideoId).toBe(true);
    expect(info.videoId).toBe(VID);
    expect(info.playlistId).toBe(LIST);
    expect(info.reason).toBe('youtube_playlist');
  });

  it('detects a youtu.be link that includes a list query param', () => {
    const info = detectPlaylistLink(`https://youtu.be/${VID}?list=${LIST}&index=3`);
    expect(info.isPlaylist).toBe(true);
    expect(info.hasVideoId).toBe(true);
    expect(info.videoId).toBe(VID);
    expect(info.playlistId).toBe(LIST);
  });

  it('detects a YouTube pure playlist URL without a video ID', () => {
    const info = detectPlaylistLink(`https://www.youtube.com/playlist?list=${LIST}`);
    expect(info.isPlaylist).toBe(true);
    expect(info.hasVideoId).toBe(false);
    expect(info.videoId).toBeNull();
    expect(info.playlistId).toBe(LIST);
  });

  it('does not flag a normal YouTube video URL', () => {
    const info = detectPlaylistLink(`https://www.youtube.com/watch?v=${VID}`);
    expect(info.isPlaylist).toBe(false);
    expect(info.hasVideoId).toBe(true);
    expect(info.videoId).toBe(VID);
  });

  it('detects SoundCloud sets, Bandcamp albums, and Vimeo showcases', () => {
    expect(detectPlaylistLink('https://soundcloud.com/artist/sets/my-playlist').isPlaylist).toBe(true);
    expect(detectPlaylistLink('https://artist.bandcamp.com/album/some-record').isPlaylist).toBe(true);
    expect(detectPlaylistLink('https://vimeo.com/showcase/123456').isPlaylist).toBe(true);
    expect(detectPlaylistLink('https://example.com/music/playlist/chill').isPlaylist).toBe(true);
  });

  it('ignores empty, malformed, or non-http URLs', () => {
    expect(detectPlaylistLink('').isPlaylist).toBe(false);
    expect(detectPlaylistLink('not a url').isPlaylist).toBe(false);
    expect(detectPlaylistLink('ftp://example.com/playlist?list=1').isPlaylist).toBe(false);
  });
});

describe('findPlaylistLinks', () => {
  it('returns only the playlist entries from a mixed list', () => {
    const result = findPlaylistLinks([
      `https://www.youtube.com/watch?v=${VID}`,
      `https://www.youtube.com/playlist?list=${LIST}`,
      'https://soundcloud.com/user/sets/mix',
    ]);
    expect(result).toHaveLength(2);
    expect(result.map((r) => r.reason)).toEqual(['youtube_playlist', 'soundcloud_set']);
  });
});

describe('formatPlaylistItems', () => {
  it('deduplicates, sorts, and compresses consecutive indices', () => {
    expect(formatPlaylistItems([])).toBe('');
    expect(formatPlaylistItems([3])).toBe('3');
    expect(formatPlaylistItems([8, 2, 1, 3, 2, 5, 7, 0, -1])).toBe('1-3,5,7-8');
  });
});
