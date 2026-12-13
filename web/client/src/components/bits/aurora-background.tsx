/** Layered aurora + grid + grain backdrop (ReactBits-inspired, zero deps). */
export function AuroraBackground() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-[#08080c]">
      <div className="absolute -top-[30rem] left-1/2 h-[46rem] w-[70rem] -translate-x-1/2 rounded-full bg-[radial-gradient(closest-side,rgba(124,58,237,0.32),transparent)] blur-[90px] animate-aurora" />
      <div className="absolute top-[18%] -left-[18%] h-[34rem] w-[34rem] rounded-full bg-[radial-gradient(closest-side,rgba(14,165,233,0.22),transparent)] blur-[80px] animate-aurora-slow" />
      <div className="absolute -right-[12%] bottom-[-10%] h-[38rem] w-[38rem] rounded-full bg-[radial-gradient(closest-side,rgba(236,72,153,0.16),transparent)] blur-[90px] animate-aurora-slower" />
      <div className="absolute inset-0 bg-[linear-gradient(to_right,rgba(255,255,255,0.035)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.035)_1px,transparent_1px)] bg-[size:64px_64px] [mask-image:radial-gradient(ellipse_75%_60%_at_50%_0%,black,transparent)]" />
      <div className="noise absolute inset-0 opacity-[0.035]" />
    </div>
  );
}
