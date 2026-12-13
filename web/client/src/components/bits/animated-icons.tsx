import { motion } from 'motion/react';

const spring = { type: 'spring' as const, stiffness: 380, damping: 18 };

type IconProps = { className?: string };

function Svg({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <motion.svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      initial="rest"
      animate="rest"
      whileHover="hover"
      aria-hidden="true"
    >
      {children}
    </motion.svg>
  );
}

export function DownloadIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <path d="M12 3v13" />
      <motion.path
        d="m7 11 5 5 5-5"
        variants={{ rest: { y: 0 }, hover: { y: 2.5 } }}
        transition={spring}
      />
      <path d="M5 21h14" />
    </Svg>
  );
}

export function TrashIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <motion.g
        style={{ transformOrigin: '12px 6px' }}
        variants={{ rest: { rotate: 0 }, hover: { rotate: -14 } }}
        transition={spring}
      >
        <path d="M4 6h16" />
        <path d="M10 11v6M14 11v6" />
      </motion.g>
      <motion.path
        d="M6 6l1 14h10l1-14"
        variants={{ rest: { x: 0 }, hover: { x: [0, -1, 1, 0] } }}
        transition={{ duration: 0.35 }}
      />
      <path d="M9 6V4h6v2" />
    </Svg>
  );
}

export function CopyIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <motion.rect
        x="8"
        y="8"
        width="12"
        height="12"
        rx="2.5"
        variants={{ rest: { x: 0, y: 0 }, hover: { x: -1.5, y: -1.5 } }}
        transition={spring}
      />
      <rect x="4" y="4" width="12" height="12" rx="2.5" />
    </Svg>
  );
}

export function PlayIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <motion.path
        d="M9 7.5v9l7.5-4.5L9 7.5Z"
        fill="currentColor"
        variants={{ rest: { scale: 1 }, hover: { scale: 1.12 } }}
        transition={spring}
        style={{ transformOrigin: '12px 12px' }}
      />
      <circle cx="12" cy="12" r="9" />
    </Svg>
  );
}

export function SparkleIcon({ className }: IconProps) {
  return (
    <Svg className={className}>
      <motion.path
        d="M12 3.5c.6 4.7 3.3 7.4 8 8-4.7.6-7.4 3.3-8 8-.6-4.7-3.3-7.4-8-8 4.7-.6 7.4-3.3 8-8Z"
        variants={{ rest: { rotate: 0, scale: 1 }, hover: { rotate: 25, scale: 1.08 } }}
        transition={spring}
        style={{ transformOrigin: '12px 12px' }}
      />
      <motion.path
        d="M19 3.5v3M17.5 5h3"
        variants={{ rest: { opacity: 0.5, scale: 0.9 }, hover: { opacity: 1, scale: 1.1 } }}
        transition={spring}
      />
    </Svg>
  );
}
