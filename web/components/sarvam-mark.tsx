import Image from "next/image";

/** In English everywhere, as part of their mark. Sarvam's own file, unchanged, as sarvam.ai/brand-guidelines asks: black on light, linked. */
export function SarvamMark({ className = "", children }: { className?: string; children: string }) {
  return (
    <a
      href="https://www.sarvam.ai"
      lang="en"
      className={`flex min-h-12 flex-wrap items-center gap-x-3 gap-y-1 text-lg text-muted ${className}`}
    >
      {children}
      <Image src="/sarvam-wordmark.svg" alt="Sarvam AI" width={202} height={32} unoptimized className="h-4 w-auto" />
    </a>
  );
}
