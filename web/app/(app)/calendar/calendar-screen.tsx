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
import { useWords } from "@/components/screens";
import { useWide } from "@/components/wide";
import { api, useLoad } from "@/lib/api";
import { DID } from "@/lib/at-once";
import { type Calendar, type Draft, dayHeading, EMPTY, isOn, toShow } from "@/lib/calendar";
import { canLieOver } from "@/lib/over-page";
import type { Person } from "@/lib/people";
import { dateIn, ownZone } from "@/lib/times";
import { heading, hint, primary, quiet, secondary, title } from "@/lib/ui";
import { PlannedCard, Suggested, TalkedCard, TheirCard } from "./cards";
import { Days } from "./days";
import { beside, Close, OverMonth, type Place } from "./over-month";
import { ReminderForm } from "./reminder-form";
import { ThisMonth } from "./this-month";

type Heard = Omit<Draft, "id"> & { said: string };

const SUGGESTED = 3; // good days to come

type Props = {
  openOn: string | null;
  /** How many calls a plan has just put here. */
  added: { yours: number; others: number };
};

export function CalendarScreen({ openOn, added }: Props) {
  const words = useWords();
  const t = words.calendar;
  const wide = useWide();
  const zone = encodeURIComponent(ownZone());
  const { data, failed, reload } = useLoad<Calendar>(`/api/calendar?timezone=${zone}`);
  const { data: people, failed: noPeople, reload: again } = useLoad<Person[]>("/api/people");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [chosen, setDay] = useState(openOn);
  /** A day to show below the month: an address or a saved reminder opened it. */
  const [asked, setAsked] = useState(openOn);
  const [whole, setWhole] = useState(false);
  /** Where the pressed day lies over the month, on a wide screen. */
  const [over, setOver] = useState<Place | null>(null);
  const [letters, setLetters] = useState(0);

  useEffect(() => {
    window.addEventListener(DID, reload);
    return () => window.removeEventListener(DID, reload);
  }, [reload]);
  useEffect(() => {
    const close = () => setOver(null); // its day has moved
    window.addEventListener("resize", close);
    return () => window.removeEventListener("resize", close);
  }, []);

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
  }

  function close(savedOn?: string) {
    if (savedOn) {
      setDay(savedOn);
      setAsked(savedOn);
    }
    setDraft(null);
    refresh();
  }

  if (draft) {
    return (
      <ReminderForm
        page
        draft={draft}
        people={people.filter((person) => !person.stopped)}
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

  function marks(date: string) {
    const here = planned(date);
    const before = talks(date);
    const calls = theirs(date);
    return {
      reminder: here.some((entry) => entry.reminder),
      suggested: here.some((entry) => !entry.reminder),
      talked: before.length > 0,
      others: calls.length > 0,
      names: [
        ...new Set([...here, ...before].map((one) => one.name)),
        ...calls.map((one) => words.family.theyCall(one.caller_name, one.name)),
      ],
    };
  }

  const month = wide && whole;
  const shown = month ? today : day;
  const later = ahead.filter((entry) => !entry.reminder && !isOn(entry, shown));

  /** Everything on one day, under its name. `lies` over the month, or stands below it. */
  function onDay(date: string, lies = false) {
    const [entries, before, calls] = [planned(date), talks(date), theirs(date)];
    return (
      <section className="flex flex-col gap-3">
        <header className="flex items-center justify-between gap-4">
          <h2 className={heading}>{dayHeading(date, words)}</h2>
          {lies ? (
            <Close />
          ) : (
            date !== today && (
              <button
                type="button"
                onClick={() => {
                  setDay(today);
                  setAsked(null);
                }}
                className={quiet}
              >
                {words.nav.today}
              </button>
            )
          )}
        </header>
        {!entries.length && !before.length && !calls.length && <p className="text-xl">{t.empty}</p>}
        <ul className="flex flex-col gap-3">
          {entries.map((entry) => (
            <li key={`${entry.kind}-${entry.reminder?.id ?? entry.person_id}`}>
              <PlannedCard
                entry={entry}
                isToday={date === today}
                onChange={(changed) => {
                  setOver(null);
                  setDraft(changed);
                }}
                onDone={refresh}
              />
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
    );
  }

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
            onDay={(date) => {
              setDay(date);
              setAsked(null);
              setOver(null); // also when another month was opened
            }}
            whole={whole}
            onWhole={(open) => {
              setWhole(open);
              setOver(null);
            }}
            onPress={(cell, date) => {
              if (!month) return;
              if (canLieOver()) setOver(beside(cell));
              else setAsked(date);
            }}
          />
        </Column>
        {/* A week has its people right below it. Below a whole month they would be out of sight on a
            wide screen, so there they lie over it, and today's stay below. */}
        {month && over && (
          <OverMonth
            key={`${day} ${over.left}`}
            name={dayHeading(day, words)}
            place={over}
            // By then another day may have been pressed, which stays.
            onClose={() => setOver((now) => (now === over ? null : now))}
          >
            {onDay(day, true)}
          </OverMonth>
        )}
        {month && asked && asked !== today && onDay(asked)}
        {onDay(shown)}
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
            <LetterFromHome bare people={people} onKept={() => setLetters(letters + 1)} />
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
