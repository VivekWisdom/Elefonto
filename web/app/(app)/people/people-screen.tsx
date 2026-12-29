"use client";

import Link from "next/link";
import { Avatar } from "@/components/avatar";
import { Chevron } from "@/components/chevron";
import { Column, Columns, sheet } from "@/components/columns";
import { FamilyCallLine } from "@/components/family-call-line";
import { Foot } from "@/components/foot";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { useMe, useWords } from "@/components/screens";
import { useLoad } from "@/lib/api";
import { inOrder, onScreen } from "@/lib/order";
import { accountWords, canWrite, inShort, type Person } from "@/lib/people";
import { hint, primary, title } from "@/lib/ui";
import type { Words } from "@/lib/words";
import { Groups } from "./groups";

function standing(person: Person, words: Words, texts: boolean) {
  const t = words.people;
  if (person.connection === "ended") return accountWords(words, texts).apart(person.name);
  if (person.stopped) return t.stopped;
  if (person.may_have_stopped) return t.mayHaveStopped;
  if (person.is_practice) return t.toTry;
  if (person.is_sample) return words.person.sample;
  if (person.consent_at) return null;
  return person.invited ? words.account.invited : t.notAsked;
}

export function PeopleScreen() {
  const { data, failed, reload } = useLoad<Person[]>("/api/people");
  const t = useWords();
  const texts = canWrite(useMe());
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  const shown = onScreen(data);
  // Hidden in the list, but never out of reach: their page has the earlier calls and "Start over".
  const hidden = data.find((person) => !shown.includes(person));
  return (
    <Columns className="wide:grid-rows-[auto_auto_1fr]">
      <h1 className={`${title} wide:pb-6`}>{t.people.title}</h1>
      <div className="contents wide:col-start-2 wide:row-start-2 wide:block wide:not-empty:pb-6">
        <FamilyCallLine />
      </div>
      <ul
        aria-label={t.circles.yours}
        className={`-my-4 flex flex-col divide-y divide-foreground/10 wide:col-start-1 wide:row-span-2 wide:row-start-2 wide:my-0 ${sheet} wide:py-1`}
      >
        {inOrder(shown).map((person) => (
          <li key={person.id}>
            <Link
              href={`/people/${person.id}`}
              className="flex flex-col gap-1 py-4 focus-visible:outline-4 focus-visible:outline-foreground wide:grid wide:grid-cols-[auto_1fr] wide:gap-x-4"
            >
              <span className="hidden wide:row-span-3 wide:block wide:self-center">
                <Avatar id={person.id} name={person.name} />
              </span>
              <span className="text-2xl font-semibold wide:col-start-2 wide:text-xl">{person.name}</span>
              {!person.is_practice && <span className={`${hint} wide:col-start-2`}>{inShort(person, t)}</span>}
              {standing(person, t, texts) && (
                <span className={`text-lg wide:col-start-2 ${person.may_have_stopped ? "text-danger" : "text-accent"}`}>
                  {standing(person, t, texts)}
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
      <Column className="wide:col-start-2 wide:row-start-3">
        <Foot aboveTabs>
          <Link href="/people/new" className={primary}>
            {t.addSomeone}
          </Link>
        </Foot>
        <Groups />
        {hidden && (
          <Link
            href={`/people/${hidden.id}`}
            className="flex min-h-14 items-center gap-3 border-t border-foreground/10 py-2 text-xl font-semibold focus-visible:outline-4 focus-visible:outline-foreground"
          >
            <span className="min-w-0 flex-1">{t.practiceCall}</span>
            <span className="text-muted">
              <Chevron />
            </span>
          </Link>
        )}
      </Column>
    </Columns>
  );
}
