import { motion } from 'motion/react';
import { useState } from 'react';

import { cn } from '@/lib/utils';

type Item<T extends string> = {
  value: T;
  label: string;
  count?: number;
};

type Props<T extends string> = {
  items: readonly Item<T>[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
  ariaLabel?: string;
};

/** ReactBits-style gooey tabs: a blurred pill that melts between options. */
export function GooeyTabs<T extends string>({ items, value, onChange, className, ariaLabel }: Props<T>) {
  const [hovered, setHovered] = useState<T | null>(null);
  const filterId = `gooey-${(ariaLabel ?? 'tabs').replace(/\s+/g, '-').toLowerCase()}`;
  const layoutId = `${filterId}-pill`;

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={cn(
        'relative inline-flex select-none items-stretch rounded-full border border-white/10 bg-white/[0.03] p-1.5 shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]',
        className,
      )}
    >
      <svg width="0" height="0" className="absolute" aria-hidden="true">
        <defs>
          <filter id={filterId} x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="6" result="blur" />
            <feColorMatrix
              in="blur"
              mode="matrix"
              values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 20 -9"
              result="goo"
            />
            <feBlend in="SourceGraphic" in2="goo" />
          </filter>
        </defs>
      </svg>

      <div className="pointer-events-none absolute inset-1.5" style={{ filter: `url(#${filterId})` }}>
        <div className="flex h-full gap-1">
          {items.map((item) => {
            const active = item.value === value;
            const hover = item.value === hovered;
            return (
              <div key={item.value} className="relative flex-1 basis-0">
                {active ? (
                  <motion.span
                    layoutId={layoutId}
                    className="absolute inset-0 rounded-full bg-white"
                    transition={{ type: 'spring', stiffness: 340, damping: 30 }}
                  />
                ) : hover ? (
                  <span className="absolute inset-0 rounded-full bg-white/25" />
                ) : null}
              </div>
            );
          })}
        </div>
      </div>

      <div className="relative flex gap-1">
        {items.map((item) => {
          const active = item.value === value;
          return (
            <button
              key={item.value}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onChange(item.value)}
              onPointerEnter={() => setHovered(item.value)}
              onPointerLeave={() => setHovered(null)}
              className={cn(
                'relative z-10 flex flex-1 basis-0 items-center justify-center gap-1.5 rounded-full px-4 py-2 text-xs font-medium whitespace-nowrap transition-colors',
                active ? 'text-zinc-950' : 'text-zinc-400 hover:text-white',
              )}
            >
              {item.label}
              {typeof item.count === 'number' ? (
                <span
                  className={cn(
                    'rounded-full px-1.5 py-0.5 text-[10px] leading-none tabular-nums',
                    active ? 'bg-black/10 text-black/70' : 'bg-white/10 text-white/60',
                  )}
                >
                  {item.count}
                </span>
              ) : null}
            </button>
          );
        })}
      </div>
    </div>
  );
}
