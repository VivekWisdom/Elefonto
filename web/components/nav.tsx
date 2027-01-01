"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { TABS, tabOf } from "@/lib/tabs";
import { ElephantButton } from "./elephant-button";
import { Wordmark } from "./logo/wordmark";
import { NavPeople } from "./nav-people";
import { Small, useMe } from "./screens";

const ICONS: Record<(typeof TABS)[number]["name"], string> = {
  today:
    "M12 7.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9ZM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6 19 19M19 5l-1.4 1.4M6.4 17.6 5 19",
  calendar:
    "M6 5h12a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM4 10h16M8 3v4M16 3v4",
  people:
    "M9 4.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7ZM2.5 20a6.5 6.5 0 0 1 13 0M16 5a3.5 3.5 0 0 1 0 6.5M18 14.5a6.5 6.5 0 0 1 3.5 5.5",
  settings:
    "M4 7h9M17 7h3M4 17h3M11 17h9M15 5a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM9 15a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z",
};

/**
 * Below the page. On a wide screen it is beside it, with the logo and the user's people, and
 * Settings at its end. `at` is the page it shows for, where the address doesn't say it. `children` is
 * the elephant when he is open: on a phone he stands on top of the tabs, so they stay in reach.
 */
export function Nav({ at, children }: { at?: string; children?: React.ReactNode }) {
  const here = usePathname();
  const tab = tabOf(at ?? here);
  if (useMe()?.deactivated) return null; // the only page left with a menu is that of a long call
  return (
    <div className="group/tabs sticky bottom-0 z-20 wide:contents">
      {children}
      <nav className="border-t border-foreground/10 bg-background wide:sticky wide:top-0 wide:z-10 wide:order-first wide:flex wide:h-dvh wide:w-(--menu) wide:shrink-0 wide:flex-col wide:gap-1 wide:border-t-0 wide:border-r wide:bg-white/60 wide:px-3 wide:py-5">
        <Link
          href="/"
          tabIndex={-1}
          aria-hidden
          className="hidden wide:-order-2 wide:mb-4 wide:block wide:px-3"
        >
          <Wordmark className="h-14" />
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
                  className={`flex min-h-16 items-center justify-center border-t-4 px-1 text-center text-lg leading-tight font-semibold max-[400px]:[&:lang(ml)]:text-base max-[400px]:[ul:has(button)_&]:text-base max-[400px]:[ul:has(button)_&:is(:lang(ta),:lang(ml))]:text-sm max-[340px]:[ul:has(button)_&:lang(ml)]:px-0 max-[340px]:[ul:has(button)_&:lang(ml)]:text-xs focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground wide:min-h-14 wide:justify-start wide:gap-4 wide:rounded-xl wide:border-t-0 wide:px-3 wide:text-left wide:text-2xl ${
                    open
                      ? "border-accent text-accent wide:bg-accent/10"
                      : "border-transparent text-muted wide:hover:bg-foreground/5"
                  }`}
                >
                  <svg
                    viewBox="0 0 24 24"
                    aria-hidden
                    className="hidden size-7 shrink-0 fill-none stroke-current stroke-2 wide:block"
                  >
                    <path d={ICONS[name]} strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  <Small word={name} />
                </Link>
              </li>
            );
            // The elephant stands in the middle of the four. On a wide screen he floats at the bottom right.
            return name === "people" ? [<ElephantButton key="elephant" />, page] : page;
          })}
        </ul>
        <NavPeople at={at ?? here} />
      </nav>
    </div>
  );
}
