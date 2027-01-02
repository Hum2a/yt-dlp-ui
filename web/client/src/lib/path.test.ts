import { describe, expect, it } from 'vitest';

import { joinLocalPath } from './path';

describe('joinLocalPath', () => {
  it('uses backslashes for Windows base directories', () => {
    expect(joinLocalPath('C:\\Users\\demo\\downloads\\', 'sub/video.mp4')).toBe(
      'C:\\Users\\demo\\downloads\\sub\\video.mp4',
    );
  });

  it('uses forward slashes for POSIX base directories', () => {
    expect(joinLocalPath('/home/demo/downloads/', '/sub/video.mp4')).toBe(
      '/home/demo/downloads/sub/video.mp4',
    );
  });
});
