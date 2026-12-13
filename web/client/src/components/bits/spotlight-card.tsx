import { useRef } from 'react';
import type { CSSProperties, ReactNode } from 'react';

import { cn } from '@/lib/utils';

type Props = {
  children: ReactNode;
  className?: string;
};

/** Card that follows the pointer with a soft spotlight (21st.dev-style). */
export function SpotlightCard({ children, className }: Props) {
  const ref = useRef<HTMLDivElement>(null);

  return (
    <div
      ref={ref}
      onPointerMove={(event) => {
        const node = ref.current;
        if (!node) return;
        const rect = node.getBoundingClientRect();
        node.style.setProperty('--spot-x', `${event.clientX - rect.left}px`);
        node.style.setProperty('--spot-y', `${event.clientY - rect.top}px`);
      }}
      className={cn('group relative overflow-hidden', className)}
      style={{ '--spot-x': '50%', '--spot-y': '0px' } as CSSProperties}
    >
      <div className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-300 group-hover:opacity-100 bg-[radial-gradient(520px_circle_at_var(--spot-x)_var(--spot-y),rgba(139,92,246,0.14),transparent_65%)]" />
      {children}
    </div>
  );
}
