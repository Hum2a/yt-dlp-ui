"""Tests for the metadata preview route.

yt-dlp is replaced with a fake ``YoutubeDL`` so the tests stay offline while the
normalisation and error handling run for real.
"""

from __future__ import annotations

import pytest

from app import preview


class FakeYDL:
    """Stand-in for ``yt_dlp.YoutubeDL`` that returns canned info dicts."""

    def __init__(self, results):
        self.results = results
        self.seen = []

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def extract_info(self, url, download=False):
        self.seen.append(url)
        result = self.results[url]
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def fake_ydl(monkeypatch):
    import yt_dlp

    def install(results):
        fake = FakeYDL(results)
        monkeypatch.setattr(yt_dlp, 'YoutubeDL', lambda opts: fake)
        return fake

    return install


VIDEO = {
    'id': 'abc123',
    'title': 'A clip',
    'uploader': 'Someone',
    'duration': 95,
    'view_count': 1234,
    'upload_date': '20240102',
    'webpage_url': 'https://example.com/watch?v=abc123',
    'description': 'x' * 900,
    'thumbnail': 'https://example.com/t.jpg',
    'thumbnails': [
        {'url': 'https://example.com/1.jpg', 'width': 120, 'height': 90},
        {'url': 'https://example.com/2.jpg', 'width': 320, 'height': 180, 'preference': 1},
        {'not': 'a thumbnail'},
        {'url': ''},
    ],
    'formats': [
        {'format_id': '18', 'ext': 'mp4', 'height': 360, 'tbr': 500, 'vcodec': 'h264', 'acodec': 'aac'},
        {'format_id': '137', 'ext': 'mp4', 'height': 1080, 'tbr': 4500, 'vcodec': 'h264', 'acodec': 'none'},
        {'format_id': '140', 'ext': 'm4a', 'height': None, 'tbr': 128, 'vcodec': 'none', 'acodec': 'aac'},
        'not a format',
    ],
    'subtitles': {'en': [], 'de': []},
    'automatic_captions': {'en': [], 'fr': []},
}


def test_fmt_int_handles_junk():
    assert preview._fmt_int(5) == 5
    assert preview._fmt_int('7') == 7
    assert preview._fmt_int(None) is None
    assert preview._fmt_int('') is None
    assert preview._fmt_int('soon') is None


def test_thumbnails_drops_invalid_entries():
    items = preview._thumbnails(VIDEO)

    assert [item['url'] for item in items] == ['https://example.com/1.jpg', 'https://example.com/2.jpg']
    assert items[1]['preference'] == 1


def test_format_summary_falls_back_to_the_approximate_size():
    summary = preview._format_summary({'format_id': '22', 'filesize_approx': 2048, 'tbr': 123.456})

    assert summary['filesize'] == 2048
    assert summary['tbr'] == 123.5
    assert summary['abr'] is None


def test_a_video_is_normalised_with_formats_sorted_best_first():
    body = preview._normalise(VIDEO, 'https://example.com/watch?v=abc123')

    assert body['ok'] is True
    assert body['kind'] == 'video'
    assert body['duration'] == 95
    assert body['view_count'] == 1234
    assert len(body['description']) == 600
    assert [fmt['format_id'] for fmt in body['formats']] == ['137', '18', '140']
    assert body['format_count'] == 3
    assert body['subtitles'] == ['de', 'en']
    assert body['automatic_captions'] == ['en', 'fr']


def test_a_playlist_is_normalised_with_indexed_entries():
    info = {
        'id': 'PL1',
        'title': 'A playlist',
        'uploader': 'Someone',
        'entries': [
            {'id': 'one', 'title': 'One', 'duration': 10, 'url': 'https://example.com/1'},
            {'id': 'two', 'title': 'Two', 'duration': '20', 'webpage_url': 'https://example.com/2'},
            None,
        ],
    }

    body = preview._normalise(info, 'https://example.com/playlist')

    assert body['kind'] == 'playlist'
    assert body['item_count'] == 2
    assert [entry['index'] for entry in body['entries']] == [1, 2]
    assert body['entries'][1]['url'] == 'https://example.com/2'
    assert body['webpage_url'] == 'https://example.com/playlist'
    assert body['entries_truncated'] is False


def test_a_huge_playlist_is_truncated():
    info = {'id': 'PL2', 'entries': [{'id': str(i)} for i in range(preview._MAX_ENTRIES + 5)]}

    body = preview._normalise(info, 'https://example.com/playlist')

    assert body['item_count'] == preview._MAX_ENTRIES + 5
    assert len(body['entries']) == preview._MAX_ENTRIES
    assert body['entries_truncated'] is True


def test_preview_returns_metadata_for_a_url(client, fake_ydl):
    fake = fake_ydl({'https://example.com/watch?v=abc123': VIDEO})

    response = client.post('/api/preview', json={'urls': ['https://example.com/watch?v=abc123']})

    assert response.status_code == 200
    items = response.json()['items']
    assert len(items) == 1
    assert items[0]['kind'] == 'video'
    assert items[0]['url'] == 'https://example.com/watch?v=abc123'
    assert fake.seen == ['https://example.com/watch?v=abc123']


def test_preview_reports_a_failure_per_url(client, fake_ydl):
    fake_ydl(
        {
            'https://example.com/bad': RuntimeError('nope'),
            'https://example.com/empty': None,
            'https://example.com/good': VIDEO,
        },
    )

    response = client.post(
        '/api/preview',
        json={
            'urls': [
                'https://example.com/bad',
                'https://example.com/empty',
                'https://example.com/good',
            ],
        },
    )

    assert response.status_code == 200
    items = response.json()['items']
    assert [item['kind'] for item in items] == ['error', 'error', 'video']
    assert items[0]['error'] == 'nope'
    assert items[1]['error'] == 'No metadata returned'


def test_preview_rejects_non_http_urls(client):
    response = client.post('/api/preview', json={'urls': ['file:///etc/passwd']})

    assert response.status_code == 400
    assert 'Only http(s) URLs' in response.json()['detail']


def test_preview_rejects_an_empty_request(client):
    assert client.post('/api/preview', json={'urls': []}).status_code == 422
    assert client.post('/api/preview', json={'urls': ['   ']}).status_code == 400


def test_preview_validates_the_url_count(client):
    assert client.post('/api/preview', json={'urls': ['https://x'] * 17}).status_code == 422
