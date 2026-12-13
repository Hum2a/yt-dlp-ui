import type { ButtonHTMLAttributes, ReactNode } from 'react';

import { cn } from '@/lib/utils';

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  children: ReactNode;
};

/** Shimmering gradient CTA, in the spirit of Magic UI's ShimmerButton. */
export function ShimmerButton({ className, children, ...props }: Props) {
  return (
    <button
      className={cn(
        'group relative inline-flex items-center justify-center overflow-hidden rounded-full px-6 py-3 text-sm font-semibold text-white',
        'bg-[linear-gradient(110deg,#7c3aed,#4f46e5_45%,#0891b2)] shadow-[0_10px_40px_-10px_rgba(124,58,237,0.8)]',
        'transition-transform duration-200 hover:scale-[1.02] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:scale-100',
        className,
      )}
      {...props}
    >
      <span
        aria-hidden="true"
        className="absolute inset-0 -translate-x-full bg-[linear-gradient(110deg,transparent_20%,rgba(255,255,255,0.55)_50%,transparent_80%)] transition-transform duration-700 group-hover:translate-x-full"
      />
      <span className="relative flex items-center gap-2">{children}</span>
    </button>
  );
}
