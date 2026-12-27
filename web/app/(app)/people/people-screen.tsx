"use client";

import Link from "next/link";
import { Foot } from "@/components/foot";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useWords } from "@/components/screens";
import { useLoad } from "@/lib/api";
import { inOrder } from "@/lib/order";
import { lastTalked, type Person, relationName } from "@/lib/people";
import { hint, primary, title } from "@/lib/ui";
import type { Words } from "@/lib/words";
import { Groups } from "./groups";

function standing(person: Person, words: Words) {
  const t = words.people;
  if (person.connection === "ended") return words.account.apart(person.name);
  if (person.stopped) return t.stopped;
  if (person.may_have_stopped) return t.mayHaveStopped;
  if (person.is_practice) return t.youPlayThem;
  return person.consent_at ? null : t.notAsked;
}

function about({ relation, days_since }: Person, t: Words) {
  return t.people.line(relationName(relation, t), lastTalked(days_since, t));
}

export function PeopleScreen() {
  const { data, failed, reload } = useLoad<Person[]>("/api/people");
  const t = useWords();
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return (
    <>
      <h1 className={title}>{t.people.title}</h1>
      <ul aria-label={t.circles.yours} className="-my-4 flex flex-col divide-y divide-foreground/10">
        {inOrder(data).map((person) => (
          <li key={person.id}>
            <Link
              href={`/people/${person.id}`}
              className="flex flex-col gap-1 py-4 focus-visible:outline-4 focus-visible:outline-foreground"
            >
              <span className="text-2xl font-semibold">{person.name}</span>
              {!person.is_practice && <span className={hint}>{about(person, t)}</span>}
              {standing(person, t) && (
                <span className={`text-lg ${person.may_have_stopped ? "text-danger" : "text-accent"}`}>{standing(person, t)}</span>
              )}
            </Link>
          </li>
        ))}
      </ul>
      <Foot aboveTabs>
        <Link href="/people/new" className={primary}>
          {t.addSomeone}
        </Link>
      </Foot>
      <Groups />
    </>
  );
}
