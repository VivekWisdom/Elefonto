"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { useLoad } from "@/lib/api";
import { inOrder, onScreen } from "@/lib/order";
import type { Person } from "@/lib/people";
import { Avatar } from "./avatar";
import { useWords } from "./screens";
import { useWide } from "./wide";

/** The user's people in the menu of a wide screen, one press away from every page. `at` is the page it shows for. */
export function NavPeople({ at: here }: { at: string }) {
  const wide = useWide();
  const words = useWords();
  const { data, reload } = useLoad<Person[]>(wide ? "/api/people" : null);

  // Someone may have been added, renamed or deleted on the page before.
  const last = useRef(here);
  useEffect(() => {
    if (last.current === here) return;
    last.current = here;
    reload();
  }, [here, reload]);
  useEffect(() => {
    window.addEventListener("focus", reload);
    return () => window.removeEventListener("focus", reload);
  }, [reload]);

  if (!wide || !data?.length) return null;
  return (
    <section className="flex min-h-0 flex-col gap-1 border-t border-foreground/10 pt-4">
      <h2 className="px-3 text-xl font-semibold text-muted">{words.circles.yours}</h2>
      <ul className="-mx-1 flex min-h-0 flex-col overflow-y-auto px-1 pb-1">
        {inOrder(onScreen(data)).map((person) => {
          const open = here === `/people/${person.id}`;
          return (
            <li key={person.id}>
              <Link
                href={`/people/${person.id}`}
                aria-current={open ? "page" : undefined}
                className={`flex min-h-12 items-center gap-3 rounded-xl px-2 py-1 text-xl leading-tight font-semibold focus-visible:outline-4 focus-visible:-outline-offset-4 focus-visible:outline-foreground ${
                  open ? "bg-accent/10 text-accent" : "hover:bg-foreground/5"
                }`}
              >
                <Avatar id={person.id} name={person.name} small />
                <span className="min-w-0">
                  <span className="block truncate">{person.name}</span>
                  {person.may_have_stopped && (
                    <span className="block text-base font-normal text-danger">{words.people.mayHaveStopped}</span>
                  )}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
