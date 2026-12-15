import { describe, expect, it } from 'vitest';

import { defaultDownloadOptions, downloadOptionsToApiPayload } from './downloadOptions';

/**
 * Keys `web/server/app/ydl_opts.py` actually reads from the JSON body. Anything
 * outside this list is dropped by the server, so the client must not send it.
 */
const SERVER_ALLOWLIST = new Set([
  'format_preset',
  'format_custom',
  'noplaylist',
  'playlist_items',
  'merge_output_format',
  'prefer_free_formats',
  'restrictfilenames',
  'writesubtitles',
  'writeautomaticsub',
  'subtitleslangs',
  'embedsubtitles',
  'writethumbnail',
  'embedthumbnail',
  'writeinfojson',
  'writedescription',
  'use_download_archive',
  'extra_options',
  'no_sponsorblock',
  'sponsorblock_mark',
  'sponsorblock_remove',
  'sponsorblock_chapter_title',
  'extract_audio',
  'audio_codec',
  'audio_quality',
  'proxy',
  'socket_timeout',
  'retries',
  'fragment_retries',
  'concurrent_fragment_downloads',
  'geo_bypass',
  'geo_bypass_country',
]);

const options = (overrides: Partial<ReturnType<typeof defaultDownloadOptions>> = {}) => ({
  ...defaultDownloadOptions(),
  ...overrides,
});

describe('defaultDownloadOptions', () => {
  it('starts on the best preset with sensible defaults', () => {
    const o = defaultDownloadOptions();

    expect(o.formatPreset).toBe('best');
    expect(o.formatCustom).toBe('');
    expect(o.mergeOutputFormat).toBe('');
    expect(o.subtitleslangs).toBe('en.*');
    expect(o.audioCodec).toBe('mp3');
    expect(o.audioQuality).toBe('192');
    expect(o.useDownloadArchive).toBe(true);
    expect(o.noplaylist).toBe(false);
    expect(o.extractAudio).toBe(false);
  });

  it('returns a fresh object each time', () => {
    const first = defaultDownloadOptions();
    first.proxy = 'http://changed';

    expect(defaultDownloadOptions().proxy).toBe('');
  });
});

describe('downloadOptionsToApiPayload', () => {
  it('only sends keys the server allowlist understands', () => {
    const payload = downloadOptionsToApiPayload(
      options({
        formatPreset: 'custom',
        formatCustom: 'bestvideo',
        playlistItems: '1-3',
        mergeOutputFormat: 'mkv',
        subtitleslangs: 'en,de',
        sponsorblockRemove: 'sponsor',
        sponsorblockMark: 'intro',
        sponsorblockChapterTitle: 'Skipped',
        extractAudio: true,
        proxy: 'socks5://host:1080',
        socketTimeout: '30',
        retries: '5',
        fragmentRetries: '2',
        concurrentFragments: '4',
        geoBypassCountry: 'gb',
        extraOptionsJson: '{"keepvideo":true}',
      }),
    );

    for (const key of Object.keys(payload)) {
      expect(SERVER_ALLOWLIST.has(key), `${key} is not in the server allowlist`).toBe(true);
    }
  });

  it('sends no optional junk for the default state', () => {
    const payload = downloadOptionsToApiPayload(defaultDownloadOptions());

    expect(payload).toEqual({
      format_preset: 'best',
      noplaylist: false,
      writesubtitles: false,
      writeautomaticsub: false,
      embedsubtitles: false,
      writethumbnail: false,
      embedthumbnail: false,
      writeinfojson: false,
      writedescription: false,
      no_sponsorblock: false,
      extract_audio: false,
      prefer_free_formats: false,
      restrictfilenames: false,
      geo_bypass: false,
      use_download_archive: true,
      subtitleslangs: 'en.*',
    });
  });

  it.each(['best', 'best_1080', 'best_720', 'best_480', 'audio', 'custom'] as const)(
    'passes the %s preset through',
    (preset) => {
      expect(downloadOptionsToApiPayload(options({ formatPreset: preset })).format_preset).toBe(preset);
    },
  );

  it('sends a custom format when the preset is custom', () => {
    const payload = downloadOptionsToApiPayload(
      options({ formatPreset: 'custom', formatCustom: '  bv*[height<=720]+ba  ' }),
    );

    expect(payload.format_preset).toBe('custom');
    expect(payload.format_custom).toBe('bv*[height<=720]+ba');
  });

  it('trims a custom format and drops it when blank', () => {
    expect(downloadOptionsToApiPayload(options({ formatCustom: '   ' }))).not.toHaveProperty('format_custom');
  });

  it('maps every boolean toggle to its snake_case key', () => {
    const payload = downloadOptionsToApiPayload(
      options({
        noplaylist: true,
        preferFreeFormats: true,
        restrictFilenames: true,
        writesubtitles: true,
        writeautomaticsub: true,
        embedsubtitles: true,
        writethumbnail: true,
        embedthumbnail: true,
        writeinfojson: true,
        writedescription: true,
        noSponsorblock: true,
        extractAudio: true,
        geoBypass: true,
        useDownloadArchive: false,
      }),
    );

    expect(payload).toMatchObject({
      noplaylist: true,
      prefer_free_formats: true,
      restrictfilenames: true,
      writesubtitles: true,
      writeautomaticsub: true,
      embedsubtitles: true,
      writethumbnail: true,
      embedthumbnail: true,
      writeinfojson: true,
      writedescription: true,
      no_sponsorblock: true,
      extract_audio: true,
      geo_bypass: true,
      use_download_archive: false,
    });
  });

  it('sends the playlist range, merge format and subtitle languages only when set', () => {
    const set = downloadOptionsToApiPayload(
      options({ playlistItems: ' 1-5,8 ', mergeOutputFormat: 'webm', subtitleslangs: ' en,de ' }),
    );
    expect(set.playlist_items).toBe('1-5,8');
    expect(set.merge_output_format).toBe('webm');
    expect(set.subtitleslangs).toBe('en,de');

    const blank = downloadOptionsToApiPayload(
      options({ playlistItems: '  ', mergeOutputFormat: '', subtitleslangs: ' ' }),
    );
    expect(blank).not.toHaveProperty('playlist_items');
    expect(blank).not.toHaveProperty('merge_output_format');
    expect(blank).not.toHaveProperty('subtitleslangs');
  });

  it('sends the audio codec and quality only while extracting audio', () => {
    const payload = downloadOptionsToApiPayload(options({ extractAudio: true, audioCodec: 'flac', audioQuality: '320' }));
    expect(payload.audio_codec).toBe('flac');
    expect(payload.audio_quality).toBe('320');

    const off = downloadOptionsToApiPayload(options({ audioCodec: 'flac', audioQuality: '320' }));
    expect(off).not.toHaveProperty('audio_codec');
    expect(off).not.toHaveProperty('audio_quality');
  });

  it('converts numeric strings to numbers', () => {
    const payload = downloadOptionsToApiPayload(
      options({ socketTimeout: ' 30 ', retries: '5', fragmentRetries: '2', concurrentFragments: '4' }),
    );

    expect(payload.socket_timeout).toBe(30);
    expect(payload.retries).toBe(5);
    expect(payload.fragment_retries).toBe(2);
    expect(payload.concurrent_fragment_downloads).toBe(4);
  });

  it('drops numbers that are not numeric', () => {
    const payload = downloadOptionsToApiPayload(
      options({ socketTimeout: 'soon', retries: 'lots', fragmentRetries: '?', concurrentFragments: 'x' }),
    );

    expect(payload).not.toHaveProperty('socket_timeout');
    expect(payload).not.toHaveProperty('retries');
    expect(payload).not.toHaveProperty('fragment_retries');
    expect(payload).not.toHaveProperty('concurrent_fragment_downloads');
  });

  it('keeps zero so the server can clamp or reject it', () => {
    const payload = downloadOptionsToApiPayload(options({ retries: '0', concurrentFragments: '0' }));

    expect(payload.retries).toBe(0);
    expect(payload.concurrent_fragment_downloads).toBe(0);
  });

  it('sends the proxy only when set', () => {
    expect(downloadOptionsToApiPayload(options({ proxy: ' http://127.0.0.1:8080 ' })).proxy).toBe(
      'http://127.0.0.1:8080',
    );
    expect(downloadOptionsToApiPayload(options({ proxy: '   ' }))).not.toHaveProperty('proxy');
  });

  it('upper-cases and trims the geo country', () => {
    expect(downloadOptionsToApiPayload(options({ geoBypassCountry: ' gb ' })).geo_bypass_country).toBe('GB');
    expect(downloadOptionsToApiPayload(options({ geoBypassCountry: '' }))).not.toHaveProperty('geo_bypass_country');
  });

  it('sends SponsorBlock categories only when set', () => {
    const payload = downloadOptionsToApiPayload(
      options({
        sponsorblockRemove: ' sponsor, selfpromo ',
        sponsorblockMark: ' intro ',
        sponsorblockChapterTitle: ' Skipped ',
      }),
    );

    expect(payload.sponsorblock_remove).toBe('sponsor, selfpromo');
    expect(payload.sponsorblock_mark).toBe('intro');
    expect(payload.sponsorblock_chapter_title).toBe('Skipped');

    const blank = downloadOptionsToApiPayload(
      options({ sponsorblockRemove: '', sponsorblockMark: '  ', sponsorblockChapterTitle: '' }),
    );
    expect(blank).not.toHaveProperty('sponsorblock_remove');
    expect(blank).not.toHaveProperty('sponsorblock_mark');
    expect(blank).not.toHaveProperty('sponsorblock_chapter_title');
  });

  it('parses the extra options JSON object', () => {
    const payload = downloadOptionsToApiPayload(options({ extraOptionsJson: '{"keepvideo":true,"retries":3}' }));

    expect(payload.extra_options).toEqual({ keepvideo: true, retries: 3 });
  });

  it('ignores extra options that are not a JSON object', () => {
    for (const raw of ['not json', '[]', '"string"', '42', 'null']) {
      expect(downloadOptionsToApiPayload(options({ extraOptionsJson: raw }))).not.toHaveProperty('extra_options');
    }
  });
});
