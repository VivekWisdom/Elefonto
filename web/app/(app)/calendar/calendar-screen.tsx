"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Chevron } from "@/components/chevron";
import { above, Column, Columns, folds, sheet } from "@/components/columns";
import { Fold } from "@/components/fold";
import { Foot } from "@/components/foot";
import { LetterFromHome } from "@/components/letter-from-home";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { Record } from "@/components/record";
import { useMe, useWords } from "@/components/screens";
import { api, useLoad } from "@/lib/api";
import { DID } from "@/lib/at-once";
import { type Calendar, comingUp, type Draft, dayHeading, EMPTY, isOn, toShow } from "@/lib/calendar";
import { onScreen } from "@/lib/order";
import type { Person } from "@/lib/people";
import { rangOn, ringsOn, type Timed } from "@/lib/timed-calls";
import { dateIn, laterDate, ownZone } from "@/lib/times";
import { heading, hint, primary, quiet, secondary, title } from "@/lib/ui";
import { AiCard, PlannedCard, Suggested, TalkedCard, TheirCard } from "./cards";
import { Days } from "./days";
import { ReminderForm } from "./reminder-form";
import { ThisMonth } from "./this-month";

type Heard = Omit<Draft, "id"> & { said: string };

const SUGGESTED = 3; // good days to come
const COMING = 3; // below a day with nothing on it

type Props = {
  openOn: string | null;
  /** How many calls a plan has just put here. */
  added: { yours: number; others: number };
};

export function CalendarScreen({ openOn, added }: Props) {
  const words = useWords();
  const t = words.calendar;
  const zone = encodeURIComponent(ownZone());
  const { data, failed, reload } = useLoad<Calendar>(`/api/calendar?timezone=${zone}`);
  const { data: people, failed: noPeople, reload: again } = useLoad<Person[]>("/api/people");
  // If they can't be read, the rest of the calendar still shows. The page of a person says so.
  const timed = useLoad<Timed[]>(useMe()?.times_calls ? "/api/timed-calls" : null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [chosen, setDay] = useState(openOn);
  const [whole, setWhole] = useState(false);
  const [letters, setLetters] = useState(0);

  useEffect(() => {
    window.addEventListener(DID, reload);
    return () => window.removeEventListener(DID, reload);
  }, [reload]);

  if (!data || !people) {
    const error = failed ?? noPeople;
    if (!error) return <Loading />;
    return (
      <LoadFailed
        error={error}
        onRetry={() => {
          reload();
          again();
        }}
      />
    );
  }

  function refresh() {
    reload();
    again(); // when they last talked
    timed.reload();
  }

  function close(savedOn?: string) {
    if (savedOn) setDay(savedOn);
    setDraft(null);
    refresh();
  }

  if (draft) {
    // A reminder that is about the practice person already can still be changed.
    const practice = people.find((person) => person.is_practice);
    const offered = draft.person_id === practice?.id ? people : onScreen(people);
    return (
      <ReminderForm
        page
        draft={draft}
        people={offered.filter((person) => !person.stopped)}
        onDone={close}
        onCancel={() => setDraft(null)}
      />
    );
  }

  // Read only once there is something to show: the page is built ahead, on no particular day.
  const today = dateIn(ownZone());
  const day = chosen ?? today;
  const { talked } = data;
  const ahead = toShow(data);
  const planned = (date: string) => ahead.filter((entry) => isOn(entry, date));
  const talks = (date: string) => talked.filter((talk) => talk.date === date);
  const theirs = (date: string) => data?.planned.filter((call) => call.date === date) ?? [];

  const timedCalls = timed.data ?? [];
  const byAi = (date: string) => timedCalls.filter((call) => ringsOn(call, date));
  const wereByAi = (date: string) => timedCalls.filter((call) => rangOn(call, date));

  function marks(date: string) {
    const rings = [...byAi(date), ...wereByAi(date)];
    const here = planned(date);
    const before = talks(date);
    const calls = theirs(date);
    return {
      reminder: here.some((entry) => entry.reminder),
      ai: rings.length > 0,
      suggested: here.some((entry) => !entry.reminder),
      talked: before.length > 0,
      others: calls.length > 0,
      names: [
        ...new Set([...here, ...rings, ...before].map((one) => one.name)),
        ...calls.map((one) => words.family.theyCall(one.caller_name, one.name)),
      ],
    };
  }

  const later = ahead.filter((entry) => !entry.reminder && !isOn(entry, day));

  const [entries, before, calls] = [planned(day), talks(day), theirs(day)];
  const [rings, rang] = [byAi(day), wereByAi(day)];
  const empty = !entries.length && !before.length && !calls.length && !rings.length && !rang.length;
  const from = day < today ? today : laterDate(day, 1);
  const next = empty
    ? [
        ...comingUp(ahead, from, COMING),
        ...timedCalls.flatMap((call) => {
          const on = call.next_at && dateIn(ownZone(), new Date(call.next_at));
          return on && on >= from ? [{ call, on }] : [];
        }),
      ]
        .sort((one, other) => one.on.localeCompare(other.on))
        .slice(0, COMING)
    : [];

  return (
    <Columns className="wide:gap-y-6">
      <h1 className={`${title} ${above}`}>{words.nav.calendar}</h1>
      <Column>
        {added.yours + added.others > 0 && (
          <p role="status" className="text-xl">
            {words.family.added(added.yours, added.others)}
          </p>
        )}
        <Column className={sheet}>
          <Days
            day={day}
            today={today}
            marks={marks}
            onDay={setDay}
            whole={whole}
            onWhole={setWhole}
          />
        </Column>
        <section className="flex flex-col gap-3">
          <header className="flex items-center justify-between gap-4">
            <h2 className={heading}>{dayHeading(day, words)}</h2>
            {day !== today && (
              <button type="button" onClick={() => setDay(today)} className={quiet}>
                {words.nav.today}
              </button>
            )}
          </header>
          {empty && <p className="text-xl">{t.empty}</p>}
          <ul className="flex flex-col gap-3">
            {entries.map((entry) => (
              <li key={`${entry.kind}-${entry.reminder?.id ?? entry.person_id}`}>
                <PlannedCard
                  entry={entry}
                  isToday={day === today}
                  mayCall={!people.find((one) => one.id === entry.person_id)?.is_sample}
                  onChange={setDraft}
                  onDone={refresh}
                />
              </li>
            ))}
            {rings.map((call) => (
              <li key={call.id}>
                <AiCard call={call} name={call.name} />
              </li>
            ))}
            {rang.map((call) => (
              <li key={`rang-${call.id}`}>
                <AiCard over call={call} name={call.name} />
              </li>
            ))}
            {calls.map((call) => (
              <li key={`theirs-${call.circle_id}-${call.person_id}-${call.their_day}`}>
                <TheirCard call={call} onGone={refresh} />
              </li>
            ))}
            {before.map((talk) => (
              <li key={`talked-${talk.person_id}`}>
                <TalkedCard talk={talk} />
              </li>
            ))}
          </ul>
        </section>
        {next.length > 0 && (
          <section className="flex flex-col gap-3">
            <h2 className={heading}>{t.comingUp}</h2>
            <ul className="flex flex-col gap-3">
              {next.map((one) =>
                "call" in one ? (
                  <li key={one.call.id}>
                    <AiCard call={one.call} name={one.call.name} on={one.on} />
                  </li>
                ) : (
                  <li key={`${one.entry.kind}-${one.entry.reminder?.id ?? one.entry.person_id}`}>
                    <PlannedCard
                      entry={one.entry}
                      on={one.on}
                      isToday={false}
                      mayCall={false}
                      onChange={setDraft}
                      onDone={refresh}
                    />
                  </li>
                ),
              )}
            </ul>
          </section>
        )}
        {later.length > 0 && (
          <section className="flex flex-col gap-3">
            <h2 className={heading}>{t.suggestions}</h2>
            <Suggested entries={later.slice(0, SUGGESTED)} people={people} onChange={setDraft} />
          </section>
        )}
      </Column>

      <Column>
        {/* One button, by voice or by hand. */}
        <Foot aboveTabs>
          <details data-tour="add" className="group">
            <summary
              className={`${primary} cursor-pointer list-none [&::-webkit-details-marker]:hidden`}
            >
              {words.declutter.add}
            </summary>
            <div className="flex flex-col gap-3 pt-3">
              <Record
                atOnce
                calm
                seconds={28}
                start={t.say}
                save={words.save}
                saving={t.writing}
                onSave={async (clip) => {
                  const path = `/api/reminders/hear?timezone=${zone}`;
                  setDraft(await api<Heard>(path, { method: "POST", body: clip }));
                }}
              />
              <p className={hint}>
                {t.example} {t.notKept}
              </p>
              <button
                type="button"
                onClick={() => setDraft({ ...EMPTY, date: day < today ? null : day })}
                className={secondary}
              >
                {t.type}
              </button>
            </div>
          </details>
        </Foot>

        <div className={folds}>
          <Fold open title={words.letter.title}>
            <LetterFromHome bare people={onScreen(people)} onKept={() => setLetters(letters + 1)} />
          </Fold>
          <Link
            href="/calendar/week"
            className="flex min-h-14 items-center gap-3 border-t border-foreground/10 py-2 focus-visible:outline-4 focus-visible:outline-foreground"
          >
            <span className="min-w-0 flex-1 font-display text-xl font-semibold">
              {words.family.weekTitle}
            </span>
            <span className="text-muted">
              <Chevron />
            </span>
          </Link>
          <Fold open title={words.month.title}>
            <ThisMonth key={letters} />
          </Fold>
        </div>
      </Column>
    </Columns>
  );
}
