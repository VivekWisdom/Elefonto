"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { TABS, tabOf } from "@/lib/tabs";
import { Small } from "./screens";

/**
 * Four names have to stand side by side on a phone, so with larger text they grow only as far as they
 * fit. `at` is the page it shows for, where the address doesn't say it.
 */
export function Nav({ at }: { at?: string }) {
  const here = usePathname();
  const tab = tabOf(at ?? here);
  return (
    <nav className="sticky bottom-0 border-t border-foreground/10 bg-background">
      <ul className="mx-auto flex max-w-md">
        {TABS.map(({ href, name }) => {
          const open = href === tab;
          return (
            <li key={href} className="flex-1">
              <Link
                href={href}
                aria-current={open ? "page" : undefined}
                className={`flex min-h-16 items-center justify-center border-t-4 px-1 text-center text-[min(1.125rem,max(18px,4.7vw))] leading-tight font-semibold max-[400px]:[&:lang(ml)]:text-[min(1rem,16px)] focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground ${
                  open ? "border-accent text-accent" : "border-transparent text-muted"
                }`}
              >
                <Small word={name} />
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
