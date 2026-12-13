import NumberFlow from '@number-flow/react';

import { cn } from '@/lib/utils';

type Props = {
  value: number;
  suffix?: string;
  prefix?: string;
  className?: string;
  decimals?: number;
};

/** Magic UI-style number ticker powered by NumberFlow. */
export function NumberTicker({ value, suffix, prefix, className, decimals = 0 }: Props) {
  return (
    <span className={cn('inline-flex items-baseline tabular-nums', className)}>
      {prefix ? <span>{prefix}</span> : null}
      <NumberFlow
        value={value}
        format={{ minimumFractionDigits: decimals, maximumFractionDigits: decimals }}
        willChange
      />
      {suffix ? <span>{suffix}</span> : null}
    </span>
  );
}
