import { describe, expect, it } from 'vitest';

import { extractYoutubeVideoId, firstYoutubeIdFromText } from './youtube';

const ID = 'dQw4w9WgXcQ';

describe('extractYoutubeVideoId', () => {
  it('reads a watch URL in its common shapes', () => {
    expect(extractYoutubeVideoId(`https://www.youtube.com/watch?v=${ID}`)).toBe(ID);
    expect(extractYoutubeVideoId(`http://youtube.com/watch?v=${ID}`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://m.youtube.com/watch?v=${ID}`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://music.youtube.com/watch?v=${ID}`)).toBe(ID);
    expect(extractYoutubeVideoId(`youtube.com/watch?v=${ID}`)).toBe(ID);
  });

  it('reads a youtu.be link, with or without query parameters', () => {
    expect(extractYoutubeVideoId(`https://youtu.be/${ID}`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://youtu.be/${ID}?si=tracking`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://youtu.be/${ID}?t=42`)).toBe(ID);
  });

  it('reads shorts, embed and live URLs', () => {
    expect(extractYoutubeVideoId(`https://www.youtube.com/shorts/${ID}`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://www.youtube.com/shorts/${ID}?feature=share`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://www.youtube.com/embed/${ID}`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://www.youtube.com/embed/${ID}?autoplay=1`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://www.youtube.com/live/${ID}`)).toBe(ID);
  });

  it('ignores extra query parameters around the id', () => {
    expect(extractYoutubeVideoId(`https://www.youtube.com/watch?feature=share&v=${ID}&list=PL123`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://www.youtube.com/watch?v=${ID}&t=42s`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://www.youtube.com/watch?v=${ID}#t=42`)).toBe(ID);
    expect(extractYoutubeVideoId(`https://www.youtube.com/watch?app=desktop&v=${ID}`)).toBe(ID);
  });

  it('trims surrounding whitespace', () => {
    expect(extractYoutubeVideoId(`  https://youtu.be/${ID}  `)).toBe(ID);
  });

  it('returns null for empty input or an id of the wrong length', () => {
    expect(extractYoutubeVideoId('')).toBeNull();
    expect(extractYoutubeVideoId('   ')).toBeNull();
    expect(extractYoutubeVideoId('https://www.youtube.com/watch?v=tooShort')).toBeNull();
    expect(extractYoutubeVideoId('https://youtu.be/dQw4w9WgXcQextra')).toBeNull();
  });

  it('returns null for URLs that are not YouTube', () => {
    expect(extractYoutubeVideoId(`https://vimeo.com/${ID}`)).toBeNull();
    expect(extractYoutubeVideoId(`https://example.com/watch?v=${ID}`)).toBeNull();
    expect(extractYoutubeVideoId(`https://notyoutube.com/watch?v=${ID}`)).toBeNull();
    expect(extractYoutubeVideoId(`https://myyoutu.be/${ID}`)).toBeNull();
    expect(extractYoutubeVideoId(`https://youtube.com.evil.test/watch?v=${ID}`)).toBeNull();
    expect(extractYoutubeVideoId(`https://example.com/?next=https://youtu.be/${ID}`)).toBeNull();
  });
});

describe('firstYoutubeIdFromText', () => {
  it('returns the first video across several lines', () => {
    const text = ['not a link', `https://youtu.be/${ID}`, 'https://youtu.be/aaaaaaaaaaa'].join('\n');

    expect(firstYoutubeIdFromText(text)).toBe(ID);
  });

  it('handles CRLF and blank lines', () => {
    const text = `\r\n\r\n   \r\nhttps://www.youtube.com/watch?v=${ID}\r\n`;

    expect(firstYoutubeIdFromText(text)).toBe(ID);
  });

  it('returns the first id when one line holds several URLs', () => {
    const text = `https://youtu.be/${ID} https://youtu.be/aaaaaaaaaaa`;

    expect(firstYoutubeIdFromText(text)).toBe(ID);
  });

  it('returns null when there is no YouTube link', () => {
    expect(firstYoutubeIdFromText('')).toBeNull();
    expect(firstYoutubeIdFromText('nothing here\nhttps://vimeo.com/123')).toBeNull();
  });
});
