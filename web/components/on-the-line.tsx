"use client";

import { useEffect } from "react";
import { useLoad } from "@/lib/api";
import type { Words } from "@/lib/words";
import { useMe, useWords } from "./screens";

export type OnTheLine = {
  id: string;
  name: string;
  /** They may need help: the alert, which has everything to do now. */
  help: string | null;
  /** They said that they can talk with the user now. */
  free?: boolean;
};

const sayOf = ({ name, free }: OnTheLine, words: Words) => (free ? words.bringIn.isFree(name) : words.live.title(name));

const LOOK_MS = 5_000; // a call with the AI lasts a few minutes at most

/** Who is on the phone with the AI right now, and apart from them who may need help. */
export function useOnTheLine() {
  const me = useMe();
  const { data, reload } = useLoad<OnTheLine[]>(me?.has_line || me?.brings_in ? "/api/live" : null);

  useEffect(() => {
    const look = () => {
      if (document.visibilityState === "visible") reload();
    };
    const timer = setInterval(look, LOOK_MS);
    document.addEventListener("visibilitychange", look);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, [reload]);

  return { help: data?.filter((one) => one.help) ?? [], on: data?.filter((one) => !one.help) ?? [] };
}

const line =
  "flex min-h-14 items-center justify-between gap-4 rounded-2xl border-2 px-5 py-3 text-xl font-semibold wrap-anywhere wide:bg-white";

/** A press opens what the alert on the phone opens. A plain load, because those pages read the ID
 * from the address. */
export function OnTheLineNow({ people }: { people: OnTheLine[] }) {
  const words = useWords();
  if (!people.length) return null;
  return (
    <div className="flex flex-col gap-3">
      {people.map((one) => {
        const { id, name, help } = one;
        return (
        <a
          key={id}
          href={help ? `/help#${help}` : `/live#${id}`}
          data-urgent={help ? true : undefined}
          className={`${line} ${help ? "border-danger text-danger" : "border-accent"}`}
        >
          {help ? words.today.mayNeedHelp(name) : sayOf(one, words)}
          <span aria-hidden>→</span>
        </a>
        );
      })}
    </div>
  );
}

/** The same for a screen reader. Always there, or it wouldn't notice when someone rings. */
export function OnTheLineSaid({ help, on }: { help: OnTheLine[]; on: OnTheLine[] }) {
  const words = useWords();
  return (
    <>
      <p role="alert" className="sr-only">
        {help.map(({ name }) => words.today.mayNeedHelp(name)).join(" ")}
      </p>
      <p role="status" className="sr-only">
        {on.map((one) => sayOf(one, words)).join(" ")}
      </p>
    </>
  );
}
