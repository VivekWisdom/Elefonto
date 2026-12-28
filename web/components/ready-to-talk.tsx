"use client";

import Link from "next/link";
import { inAList } from "@/lib/times";
import { useWords } from "./screens";

export type Ready = { id: number; name: string };

const button =
  "flex min-h-12 items-center justify-center rounded-full border-2 border-accent px-5 py-1 text-center text-lg font-semibold text-accent focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground";

/** Those who accepted an invitation in the last days, until the user has talked with them. */
export function ReadyToTalk({ people }: { people: Ready[] }) {
  const words = useWords();
  const t = words.today;
  if (!people.length) return null;
  const names = people.map((one) => one.name);
  return (
    <section className="flex flex-col gap-3 rounded-2xl border-2 border-accent px-5 py-4 wide:bg-white">
      <h2 className="text-xl font-semibold wrap-anywhere">
        {names.length === 1 ? t.readyOne(names[0]) : t.readyAll(inAList(names, words.locale))}
      </h2>
      <ul className="flex flex-wrap gap-3">
        {people.map(({ id, name }) => (
          <li key={id} className="min-w-0 wrap-anywhere">
            <Link href={`/talk?person=${id}`} className={button}>
              {t.call(name)}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
