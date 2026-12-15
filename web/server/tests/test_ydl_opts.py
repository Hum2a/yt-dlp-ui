"""Tests for turning browser options into allowlisted YoutubeDL parameters."""

from __future__ import annotations


import pytest

from app.ydl_opts import build_ytdl_opts


@pytest.fixture
def out_dir(tmp_path):
    target = tmp_path / 'out'
    target.mkdir()
    return target


def test_defaults(out_dir):
    opts = build_ytdl_opts({}, out_dir)

    assert opts['quiet'] is True
    assert opts['noprogress'] is True
    assert opts['format'] == 'bv*+ba/b'
    assert opts['paths'] == {'home': str(out_dir.resolve())}
    assert opts['outtmpl'] == {'default': '%(title)s [%(id)s].%(ext)s'}


def test_none_and_non_dict_input_are_ignored(out_dir):
    assert build_ytdl_opts(None, out_dir)['format'] == 'bv*+ba/b'
    assert build_ytdl_opts(['not', 'a', 'dict'], out_dir)['format'] == 'bv*+ba/b'


@pytest.mark.parametrize(
    ('preset', 'expected'),
    [
        ('best', 'bv*+ba/b'),
        ('best_1080', 'bv*[height<=1080]+ba/b[height<=1080]/b'),
        ('best_720', 'bv*[height<=720]+ba/b[height<=720]/b'),
        ('best_480', 'bv*[height<=480]+ba/b[height<=480]/b'),
        ('audio', 'bestaudio/best'),
    ],
)
def test_every_format_preset(out_dir, preset, expected):
    assert build_ytdl_opts({'format_preset': preset}, out_dir)['format'] == expected


def test_unknown_preset_falls_back_to_best(out_dir):
    assert build_ytdl_opts({'format_preset': 'not-a-preset'}, out_dir)['format'] == 'bv*+ba/b'


def test_custom_format_wins_over_the_preset(out_dir):
    opts = build_ytdl_opts({'format_preset': 'best_720', 'format_custom': 'bestvideo+bestaudio'}, out_dir)
    assert opts['format'] == 'bestvideo+bestaudio'


def test_without_ffmpeg_the_preset_falls_back_to_a_progressive_stream(out_dir):
    opts = build_ytdl_opts({'format_preset': 'best_720'}, out_dir, ffmpeg_available=False)
    assert opts['format'] == 'b[height<=720]/b'

    opts = build_ytdl_opts({'format_preset': 'best'}, out_dir, ffmpeg_available=False)
    assert opts['format'] == 'b'

    # Audio-only needs no merging, so the preset is kept.
    opts = build_ytdl_opts({'format_preset': 'audio'}, out_dir, ffmpeg_available=False)
    assert opts['format'] == 'bestaudio/best'


def test_booleans_are_only_set_when_true(out_dir):
    opts = build_ytdl_opts({'noplaylist': True, 'writesubtitles': False}, out_dir)
    assert opts['noplaylist'] is True
    assert 'writesubtitles' not in opts


def test_merge_output_format_is_allowlisted_and_lowercased(out_dir):
    assert build_ytdl_opts({'merge_output_format': 'MKV'}, out_dir)['merge_output_format'] == 'mkv'
    assert 'merge_output_format' not in build_ytdl_opts({'merge_output_format': 'exe'}, out_dir)


def test_subtitle_languages_accept_a_list_or_a_comma_string(out_dir):
    assert build_ytdl_opts({'subtitleslangs': ['en', ' fr ']}, out_dir)['subtitleslangs'] == ['en', 'fr']
    assert build_ytdl_opts({'subtitleslangs': 'en,fr'}, out_dir)['subtitleslangs'] == ['en', 'fr']
    assert 'subtitleslangs' not in build_ytdl_opts({'subtitleslangs': ''}, out_dir)


def test_subtitle_languages_drop_invalid_tokens(out_dir):
    opts = build_ytdl_opts({'subtitleslangs': 'en,../../etc,fr'}, out_dir)
    assert opts['subtitleslangs'] == ['en', 'fr']


def test_download_archive_lives_under_the_output_directory(out_dir):
    opts = build_ytdl_opts({'use_download_archive': True}, out_dir)
    assert opts['download_archive'] == str((out_dir / '.download-archive.txt').resolve())


def test_extra_options_are_clamped_to_their_ranges(out_dir):
    opts = build_ytdl_opts(
        {
            'extra_options': {
                'ratelimit': 10**15,
                'min_filesize': -5,
                'sleep_interval': 'abc',
                'max_sleep_interval': 120,
            },
        },
        out_dir,
    )
    assert opts['ratelimit'] == 10_000_000_000
    assert opts['min_filesize'] == 0
    assert 'sleep_interval' not in opts
    assert opts['max_sleep_interval'] == 120


def test_extra_options_boolean_flags(out_dir):
    opts = build_ytdl_opts({'extra_options': {'keepvideo': True, 'playlist_random': False}}, out_dir)
    assert opts['keepvideo'] is True
    assert 'playlist_random' not in opts


def test_extra_options_dates_must_be_eight_digits(out_dir):
    opts = build_ytdl_opts({'extra_options': {'dateafter': '20240101', 'datebefore': '2024-01-01'}}, out_dir)
    assert opts['dateafter'] == '20240101'
    assert 'datebefore' not in opts


def test_format_sort_accepts_a_string_or_a_list(out_dir):
    assert build_ytdl_opts({'extra_options': {'format_sort': 'res:1080,ext:mp4'}}, out_dir)['format_sort'] == [
        'res:1080',
        'ext:mp4',
    ]
    assert build_ytdl_opts({'extra_options': {'format_sort': ['res:720']}}, out_dir)['format_sort'] == ['res:720']
    assert 'format_sort' not in build_ytdl_opts({'extra_options': {'format_sort': 'res; rm -rf /'}}, out_dir)


def test_unknown_extra_keys_are_dropped(out_dir):
    opts = build_ytdl_opts(
        {
            'extra_options': {
                'exec_cmd': 'rm -rf /',
                'batchfile': '/etc/passwd',
                'paths': {'home': '/tmp'},
                'outtmpl': {'default': '/tmp/%(title)s'},
            },
            # Even at the top level these must never be honoured.
            'paths': {'home': '/etc'},
            'outtmpl': {'default': '/etc/%(title)s'},
        },
        out_dir,
    )
    for key in ('exec_cmd', 'batchfile'):
        assert key not in opts
    assert opts['paths'] == {'home': str(out_dir.resolve())}
    assert opts['outtmpl'] == {'default': '%(title)s [%(id)s].%(ext)s'}


def test_extract_audio_adds_a_postprocessor(out_dir):
    opts = build_ytdl_opts({'extract_audio': True, 'audio_codec': 'FLAC', 'audio_quality': '320'}, out_dir)
    assert opts['postprocessors'] == [
        {'key': 'FFmpegExtractAudio', 'preferredcodec': 'flac', 'preferredquality': '320'},
    ]


def test_extract_audio_defaults_and_falls_back_for_bad_codecs(out_dir):
    opts = build_ytdl_opts({'extract_audio': True, 'audio_codec': 'not-a-codec'}, out_dir)
    assert opts['postprocessors'][0]['preferredcodec'] == 'mp3'
    assert opts['postprocessors'][0]['preferredquality'] == '192'


def test_proxy_schemes_are_allowlisted(out_dir):
    good = 'socks5://user:pass@host:1080'
    assert build_ytdl_opts({'proxy': good}, out_dir)['proxy'] == good
    assert 'proxy' not in build_ytdl_opts({'proxy': 'ftp://host:21'}, out_dir)
    assert 'proxy' not in build_ytdl_opts({'proxy': 'javascript:alert(1)'}, out_dir)


def test_socket_timeout_range(out_dir):
    assert build_ytdl_opts({'socket_timeout': 30}, out_dir)['socket_timeout'] == 30
    assert 'socket_timeout' not in build_ytdl_opts({'socket_timeout': 0}, out_dir)
    assert 'socket_timeout' not in build_ytdl_opts({'socket_timeout': 601}, out_dir)
    assert 'socket_timeout' not in build_ytdl_opts({'socket_timeout': 'soon'}, out_dir)


def test_retry_counts_are_clamped(out_dir):
    assert build_ytdl_opts({'retries': '7'}, out_dir)['retries'] == 7
    assert build_ytdl_opts({'retries': 1000}, out_dir)['retries'] == 100
    assert build_ytdl_opts({'retries': -5}, out_dir)['retries'] == 0
    assert build_ytdl_opts({'concurrent_fragment_downloads': 0}, out_dir)['concurrent_fragment_downloads'] == 1
    assert build_ytdl_opts({'concurrent_fragment_downloads': 100}, out_dir)['concurrent_fragment_downloads'] == 32


def test_geo_bypass_country_is_upper_cased_and_validated(out_dir):
    assert build_ytdl_opts({'geo_bypass_country': 'gb'}, out_dir)['geo_bypass_country'] == 'GB'
    assert 'geo_bypass_country' not in build_ytdl_opts({'geo_bypass_country': 'GBR'}, out_dir)


def test_sponsorblock_categories(out_dir):
    opts = build_ytdl_opts(
        {'sponsorblock_mark': 'sponsor, selfpromo', 'sponsorblock_remove': 'intro'},
        out_dir,
    )
    assert opts['sponsorblock_mark'] == {'sponsor', 'selfpromo'}
    assert opts['sponsorblock_remove'] == {'intro'}

    disabled = build_ytdl_opts({'no_sponsorblock': True, 'sponsorblock_mark': 'sponsor'}, out_dir)
    assert disabled['no_sponsorblock'] is True
    assert 'sponsorblock_mark' not in disabled


def test_playlist_items_are_passed_through(out_dir):
    assert build_ytdl_opts({'playlist_items': '1-5,8'}, out_dir)['playlist_items'] == '1-5,8'
