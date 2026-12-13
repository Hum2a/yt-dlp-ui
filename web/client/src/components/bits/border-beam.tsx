import type { CSSProperties } from 'react';

import { cn } from '@/lib/utils';

type Props = {
  className?: string;
  duration?: number;
  delay?: number;
  colorFrom?: string;
  colorTo?: string;
};

/**
 * Magic UI-style border beam: a light that travels around the card edge.
 *
 * The ring is produced by masking the padded box's content area out, which is
 * more reliable across browsers than `mask-composite` utilities.
 */
export function BorderBeam({
  className,
  duration = 8,
  delay = 0,
  colorFrom = '#8b5cf6',
  colorTo = '#22d3ee',
}: Props) {
  return (
    <div
      aria-hidden="true"
      className={cn('pointer-events-none absolute inset-0 overflow-hidden rounded-[inherit]', className)}
      style={
        {
          '--beam-from': colorFrom,
          '--beam-to': colorTo,
          '--beam-duration': `${duration}s`,
          '--beam-delay': `-${delay}s`,
        } as CSSProperties
      }
    >
      <div
        className="absolute inset-0 rounded-[inherit] p-px"
        style={{
          WebkitMaskImage: 'linear-gradient(#000 0 0), linear-gradient(#000 0 0)',
          WebkitMaskClip: 'content-box, border-box',
          WebkitMaskComposite: 'xor',
          maskImage: 'linear-gradient(#000 0 0), linear-gradient(#000 0 0)',
          maskClip: 'content-box, border-box',
          maskComposite: 'exclude',
        }}
      >
        <div className="animate-border-spin absolute -inset-[150%] bg-[conic-gradient(from_0deg,transparent_0deg,transparent_300deg,var(--beam-from)_330deg,var(--beam-to)_360deg)] [animation-delay:var(--beam-delay)] [animation-duration:var(--beam-duration)]" />
      </div>
    </div>
  );
}
