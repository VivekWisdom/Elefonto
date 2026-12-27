"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { TABS, tabOf } from "@/lib/tabs";
import { Small } from "./screens";

export function Nav() {
  const tab = tabOf(usePathname());
  return (
    <nav className="sticky bottom-0 border-t border-foreground/10 bg-background">
      <ul className="mx-auto flex max-w-md">
        {TABS.map(({ href, name }) => {
          const here = href === tab;
          return (
            <li key={href} className="flex-1">
              <Link
                href={href}
                aria-current={here ? "page" : undefined}
                className={`flex min-h-16 items-center justify-center border-t-4 px-1 text-center text-lg leading-tight font-semibold max-[400px]:[&:lang(ml)]:text-base focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground ${
                  here ? "border-accent text-accent" : "border-transparent text-muted"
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
