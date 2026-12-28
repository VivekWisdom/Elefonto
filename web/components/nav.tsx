"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { TABS, tabOf } from "@/lib/tabs";
import { Small } from "./screens";

/** Below the page, and beside it on a wide screen. `at` is the page it shows for, where the address doesn't say it. */
export function Nav({ at }: { at?: string }) {
  const here = usePathname();
  const tab = tabOf(at ?? here);
  return (
    <nav className="sticky bottom-0 border-t border-foreground/10 bg-background wide:top-0 wide:order-first wide:h-dvh wide:w-60 wide:shrink-0 wide:border-t-0 wide:border-r wide:pt-10">
      <ul className="mx-auto flex max-w-md wide:flex-col">
        {TABS.map(({ href, name }) => {
          const open = href === tab;
          return (
            <li key={href} className="flex-1 wide:flex-none">
              <Link
                href={href}
                aria-current={open ? "page" : undefined}
                className={`flex min-h-16 items-center justify-center border-t-4 px-1 text-center text-lg leading-tight font-semibold max-[400px]:[&:lang(ml)]:text-base focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground wide:justify-start wide:border-t-0 wide:border-l-4 wide:px-6 wide:text-left wide:text-xl ${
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
