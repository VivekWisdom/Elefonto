import Link from "next/link";
import type { Words } from "@/lib/words";
import app from "../../app.config.json";
import { AndroidLink } from "./android-link";
import { Wordmark } from "./logo/wordmark";
import { SarvamMark } from "./sarvam-mark";

/** The marks of the places in `social` of `app.config.json`. An empty address isn't shown. */
const MARKS: Record<keyof typeof app.social, string> = {
  X: "M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z",
  LinkedIn:
    "M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 1 1 0-4.128 2.062 2.062 0 0 1 0 4.128zm1.782 13.019H3.555V9h3.564v11.452z",
  YouTube:
    "M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z",
};

const focus = "focus-visible:outline-4 focus-visible:outline-offset-2 focus-visible:outline-foreground";
const line = `flex min-h-12 items-center rounded-lg text-lg font-semibold wrap-anywhere hover:underline hover:underline-offset-4 ${focus}`;

/** Below every page that needs no space. The words come from the page, because some are always in English. */
export function Footer({ words }: { words: Words }) {
  const { guide, share, voice } = words;
  const places = Object.entries(app.social).filter(([, href]) => href);
  return (
    <footer className="-mx-6 bg-[#f3e3c8] [main_&]:mt-8 [:not(main)>&]:mx-0">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-6 py-10 md:px-12">
        <div className="flex flex-col gap-8 md:flex-row md:justify-between">
          <div className="flex flex-col items-start gap-2">
            <Wordmark className="h-12" />
            <SarvamMark>Built with</SarvamMark>
          </div>
          <nav aria-label={app.name}>
            <ul className="grid grid-cols-[minmax(0,1fr)] gap-x-12 sm:grid-cols-2">
              {[
                ["/guide", guide.title],
                ["/how-it-works#how-it-works", voice.howItWorks],
                ["/open", voice.openSource],
                ["/privacy", voice.privacy],
                ["/terms", voice.terms],
              ].map(([to, name]) => (
                <li key={to}>
                  <Link href={to} className={line}>
                    {name}
                  </Link>
                </li>
              ))}
              <li>
                <AndroidLink name={share.get} className={`${line} gap-2`} />
              </li>
              <li>
                <a href={`mailto:${app.contact}`} className={line}>
                  {app.contact}
                </a>
              </li>
            </ul>
          </nav>
          <ul className="flex flex-wrap gap-3">
            {places.map(([name, href]) => (
              <li key={name}>
                <a
                  href={href}
                  aria-label={name}
                  rel="noreferrer"
                  className={`flex size-12 items-center justify-center rounded-full border-2 border-foreground/20 hover:bg-white/60 ${focus}`}
                >
                  <svg viewBox="0 0 24 24" aria-hidden className="size-5 fill-current">
                    <path d={MARKS[name as keyof typeof MARKS]} />
                  </svg>
                </a>
              </li>
            ))}
          </ul>
        </div>
        <p lang="en" className="border-t border-foreground/15 pt-5 text-lg text-muted">
          © 2026 {app.name} · Sarvam Year-End Hackathon
        </p>
      </div>
    </footer>
  );
}
