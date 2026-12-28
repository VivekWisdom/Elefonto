"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { TABS, tabOf } from "@/lib/tabs";
import { ElephantButton } from "./elephant-button";
import { Wordmark } from "./logo/wordmark";
import { NavPeople } from "./nav-people";
import { Small } from "./screens";

const ICONS: Record<(typeof TABS)[number]["name"], string> = {
  today: "M12 7.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9ZM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6 19 19M19 5l-1.4 1.4M6.4 17.6 5 19",
  calendar: "M6 5h12a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM4 10h16M8 3v4M16 3v4",
  people: "M9 4.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7ZM2.5 20a6.5 6.5 0 0 1 13 0M16 5a3.5 3.5 0 0 1 0 6.5M18 14.5a6.5 6.5 0 0 1 3.5 5.5",
  settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM9 15a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z",
};

/**
 * Below the page. On a wide screen it is beside it, with the logo and the user's people, and
 * Settings at its end. Four names have to stand side by side on a phone, so with larger text they
 * grow only as far as they fit. `at` is the page it shows for, where the address doesn't say it.
 */
export function Nav({ at }: { at?: string }) {
  const here = usePathname();
  const tab = tabOf(at ?? here);
  return (
    <nav className="sticky bottom-0 border-t border-foreground/10 bg-background wide:top-0 wide:order-first wide:flex wide:h-dvh wide:w-64 wide:shrink-0 wide:flex-col wide:gap-1 wide:border-t-0 wide:border-r wide:bg-white/60 wide:px-3 wide:py-5">
      <Link
        href="/"
        tabIndex={-1}
        aria-hidden
        className="hidden wide:-order-2 wide:mb-4 wide:block wide:px-3"
      >
        <Wordmark className="h-10" />
      </Link>
      <ul className="mx-auto flex max-w-md wide:contents">
        {TABS.map(({ href, name }) => {
          const open = href === tab;
          const page = (
            <li
              key={href}
              className={`flex-1 wide:flex-none ${name === "settings" ? "wide:order-last wide:mt-auto" : ""}`}
            >
              <Link
                href={href}
                aria-current={open ? "page" : undefined}
                className={`flex min-h-16 items-center justify-center border-t-4 px-1 text-center text-[min(1.125rem,max(18px,4.7vw))] leading-tight font-semibold max-[400px]:[&:lang(ml)]:text-[min(1rem,16px)] max-[400px]:[ul:has(button)_&:lang(ta)]:text-[min(1rem,16px)] focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground wide:min-h-12 wide:justify-start wide:gap-3 wide:rounded-xl wide:border-t-0 wide:px-3 wide:text-left wide:text-xl ${
                  open
                    ? "border-accent text-accent wide:bg-accent/10"
                    : "border-transparent text-muted wide:hover:bg-foreground/5"
                }`}
              >
                <svg
                  viewBox="0 0 24 24"
                  aria-hidden
                  className="hidden size-6 shrink-0 fill-none stroke-current stroke-2 wide:block"
                >
                  <path d={ICONS[name]} strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                <Small word={name} />
              </Link>
            </li>
          );
          // The elephant stands in the middle of the four, or above them on a wide screen.
          return name === "people" ? [<ElephantButton key="elephant" />, page] : page;
        })}
      </ul>
      <NavPeople at={at ?? here} />
    </nav>
  );
}
