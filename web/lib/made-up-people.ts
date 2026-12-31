import type { Calendar, Entry } from "./calendar.ts";
import { CALL_LANGUAGE } from "./call-languages.ts";
import type { Screen } from "./tour.ts";
import type { Space } from "./made-up.ts";
import type { Me, Person } from "./people.ts";
import { dateIn, INDIA, laterDate, ownZone } from "./times.ts";
import type { Words } from "./words";

/**
 * The people of the tour. Nobody here is real: the two names are the made-up ones that calls use,
 * and the recap is the sample that every new space starts with.
 */

const HOUR = 3_600_000;
const EVERY_DAY = [0, 1, 2, 3, 4, 5, 6];

/** Two people: one who has agreed to calls, and one who hasn't said yes yet. */
export const AGREED = 1;
export const NOT_YET = 2;

/** Which person a screen of the tour is about. */
export const ABOUT: Partial<Record<Screen, number>> = { recap: AGREED, person: NOT_YET };

/**
 * What is switched on for them, as on the site. Only the elephant says nothing aloud and has no
 * conversation, because on the tour nobody can press anything.
 */
const ON = {
  can_tell: true,
  tell_speaks: false,
  tell_stays: true,
  tell_talks: false,
  tell_live: false,
  can_chat: true,
  can_send_messages: true,
  can_keep_words: true,
};

export function madeUpMe({ language }: Words): Me {
  return {
    setup_step: "done",
    is_visitor: false,
    is_judge: false,
    signed_in: true,
    said_adult: true,
    name: CALL_LANGUAGE[language].you,
    name_is_made_up: false,
    email: null,
    speaks_as: null,
    voice_reported: "no",
    styles: [],
    language,
    call_languages: [language],
    can_translate: false,
    has_line: false,
    can_ring_phones: false,
    rings_phones: false,
    times_calls: false,
    sees_numbers: false,
    mammi_can_answer: false,
    can_family_call: false,
    notify_key: null,
    ...ON,
  };
}

/** What the server would say about them, by path. `now` is when the tour began. */
export function madeUpSpace(words: Words, now = new Date()): Space {
  const { language, tour: t } = words;
  const zone = ownZone();
  const today = dateIn(zone, now);
  const iso = (hours: number) => new Date(now.getTime() + hours * HOUR).toISOString();

  const agreed: Person = {
    id: AGREED,
    name: CALL_LANGUAGE[language].them,
    relation: "mother",
    timezone: INDIA,
    language,
    is_adult: true,
    age_group: "60_74",
    speak_slower: false,
    wait_longer: false,
    is_practice: false,
    is_sample: false,
    every_days: 3,
    availability: { usual: [{ days: EVERY_DAY, from: "18:00", to: "20:00" }], once: [], away: [] },
    suits_now: true,
    good_today: [{ start: iso(-1), end: iso(1) }],
    next_good: null,
    opening_style: "warm",
    mood_enabled: true,
    translate_calls: false,
    phone_ending: null,
    mood_refused: false,
    consent_at: iso(-30 * 24),
    stopped: false,
    connection: "none",
    invited: false,
    has_app: false,
    details_missing: false,
    may_have_stopped: false,
    days_since: 6,
    cannot_ring: null,
  };
  const notYet: Person = {
    ...agreed,
    id: NOT_YET,
    name: t.other,
    relation: "friend",
    age_group: "40_59",
    suits_now: null,
    consent_at: null,
    days_since: 0,
    cannot_ring: "no_consent",
  };
  const nothingYet = { recaps: [], trend: [], better_time: null };
  const recap = {
    id: "sample",
    created_at: iso(-6 * 24),
    is_sample: true,
    incoming: false,
    state: "ready",
    mood: "bright",
    mood_reason: t.flowers,
    mood_reason_code: null,
    notes: [
      { kind: "fact", text: t.flowers },
      { kind: "story", text: t.umbrella },
    ],
    question: t.askFlowers,
    suggested_at: null,
    trend: [],
    call_today: false,
    has_words: false,
  };
  const chat = [
    { kind: "recap", at: recap.created_at, recap },
    { kind: "talked", at: iso(-6 * 24 + 1) },
  ];
  const noTexts = { more: false, has_texts: false, had_help: false, writing: null };
  const reminder: Entry = {
    person_id: AGREED,
    name: agreed.name,
    kind: "reminder",
    date: today,
    time: "18:00",
    ask_time: false,
    reminder: { id: 1, starts: today, note: null, repeat: "weekly" },
  };
  /** "This month" stands open on a computer. As in the app, the recap's own lines, labelled as a sample. */
  const month = {
    person_id: AGREED,
    name: agreed.name,
    title: null,
    by_model: false,
    lines: [t.flowers, t.umbrella].map((text) => ({
      text,
      when: recap.created_at,
      yours: false,
      is_sample: true,
      is_letter: false,
    })),
    talked: [recap.created_at],
  };
  const calendar: Calendar = {
    ahead: [reminder],
    talked: [{ person_id: AGREED, name: agreed.name, date: laterDate(today, -6) }],
    planned: [],
  };

  const answers: Record<string, unknown> = {
    "/api/me": madeUpMe(words),
    "/api/me/line": { shared: false, has_own: false },
    "/api/today": {
      suggestion: { person: agreed, reason: "overdue", better_time: null, question: null },
      next_up: null,
      reminders: [reminder],
      ready: [],
      did_you_talk: [],
      setup: "done",
    },
    "/api/line/calls": [],
    "/api/live": [],
    "/api/messages/answers": [],
    "/api/feedback/replies": [],
    "/api/people": [agreed, notYet],
    [`/api/people/${AGREED}`]: { ...agreed, ...nothingYet, recaps: [recap] },
    [`/api/people/${NOT_YET}`]: { ...notYet, ...nothingYet },
    [`/api/people/${AGREED}/chat`]: { ...noTexts, entries: chat },
    [`/api/people/${NOT_YET}/chat`]: { ...noTexts, entries: [] },
    [`/api/people/${AGREED}/chat/help`]: null,
    [`/api/people/${NOT_YET}/chat/help`]: null,
    [`/api/people/${AGREED}/thread`]: [{ date: laterDate(today, -6), lines: [] }],
    [`/api/people/${NOT_YET}/thread`]: [],
    [`/api/people/${AGREED}/moments`]: [],
    [`/api/people/${NOT_YET}/moments`]: [],
    "/api/words": { keep: null, undecided: false, any_saved: false, endless: false },
    "/api/words/about-me": { any: false },
    "/api/calendar": calendar,
    "/api/month": [month],
  };
  return (path) => {
    const plain = path.split("?")[0];
    return Object.hasOwn(answers, plain) ? answers[plain] : undefined;
  };
}
