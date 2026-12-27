"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, useEffect, useRef, useState } from "react";
import { Chevron } from "@/components/chevron";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { type Recap, RecapBody } from "@/components/recap-body";
import { Record } from "@/components/record";
import { useWords } from "@/components/screens";
import { ApiError, api, useLoad } from "@/lib/api";
import { EMPTY } from "@/lib/calendar";
import { goOnHere } from "@/lib/focus";
import { lastTalked, type Person, relationName } from "@/lib/people";
import {
  apart,
  asSomeone,
  type Card,
  callPath,
  chosen,
  pathOf,
  SAVED_AT,
  saveAt,
  type Someone,
} from "@/lib/tell";
import { dayAndMonth, ownZone } from "@/lib/times";
import { back, danger, hint, primary, quiet, secondary, title } from "@/lib/ui";
import type { Words } from "@/lib/words";
import { ReminderForm } from "./calendar/reminder-form";

const SECONDS = 20; // one sentence. The server takes 30

type Props = {
  /** Who to call today, and why. */
  suggestion: { person: Person; why: string } | null;
  /** Back to Today. `noted` says what was saved, and about whom. */
  onClose: (noted?: string) => void;
};

/**
 * The user says what to do, and sees what was understood. Looking and opening a page go straight
 * through. Whatever calls, saves or changes something waits for a press, and goes the ordinary way.
 * Asked who is meant, the press on a name is that press, except for "we talked": it can't be taken
 * back, so it is confirmed once with the name in the question.
 */
export function TellScreen({ suggestion, onClose }: Props) {
  const words = useWords();
  const t = words.tell;
  const router = useRouter();
  const [card, setCard] = useState<Card | null>(null);
  const [turn, setTurn] = useState(0); // each answer is read aloud, also the same one twice
  const [unsure, setUnsure] = useState(false); // nobody listened, so danger may have been missed
  const here = useRef(true);
  const canWait = suggestion && !suggestion.person.is_practice;

  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false; // an answer that comes late opens nothing
    };
  }, []);

  function show(found: Card) {
    setTurn((now) => now + 1);
    // If danger couldn't be ruled out, the page doesn't open by itself: 112 has to be seen first.
    if (found.outcome === "card" && found.task === "open" && found.page && found.checked) {
      if (found.page === "today") onClose();
      else router.push(pathOf(found.page, found.person));
      return;
    }
    // "Not today" is about the suggestion. The practice person can't be put aside, so there is
    // nothing to change, and Today shows what there is.
    const suggested = !found.person || found.person.id === suggestion?.person.id;
    if (found.task === "not_today" && found.outcome === "card" && suggested && !canWait) {
      if (found.checked) return onClose();
      return setCard({ ...found, task: "open", page: "today" });
    }
    setCard(found);
  }

  async function send(clip: Blob) {
    setUnsure(false);
    try {
      const path = `/api/tell?timezone=${encodeURIComponent(ownZone())}`;
      const found = await api<Card>(path, { method: "POST", body: clip });
      if (here.current) show(found);
    } catch (reason) {
      if (!here.current) return;
      setUnsure(true);
      // `Record` has words for a limit and for a clip that can't be used.
      if (reason instanceof ApiError && [422, 429].includes(reason.status)) throw reason;
      show({ outcome: "missed", checked: false });
    }
  }

  const checked = card ? card.checked : !unsure;
  return (
    <div className="flex flex-1 flex-col gap-6">
      <button type="button" onClick={() => onClose()} className={`${back} self-start`}>
        <Chevron back />
        {words.nav.today}
      </button>
      {/* Before the card, which may be longer than the screen. */}
      <div role="alert" className="empty:hidden">
        {!checked && (
          <a href="tel:112" className={`${secondary} text-balance text-danger`}>
            {t.inDanger}
          </a>
        )}
      </div>
      {card && !["missed", "one_thing", "unknown", "not_here"].includes(card.outcome) ? (
        <Found
          key={turn}
          card={card}
          suggestion={suggestion}
          onWho={(person) => show(chosen(card, person))}
          onAgain={() => setCard(null)}
          onClose={onClose}
        />
      ) : (
        <>
          <Ask key={card ? turn : 0} card={card} />
          <Record
            atOnce
            seconds={SECONDS}
            start={words.moment.say}
            save={words.save}
            saving={words.oneMoment}
            onSave={send}
          />
        </>
      )}
    </div>
  );
}

function Heading({ children, red }: { children: React.ReactNode; red?: boolean }) {
  return (
    <h1
      ref={goOnHere}
      tabIndex={-1}
      className={`${title} break-words outline-none ${red ? "text-danger" : ""}`}
    >
      {children}
    </h1>
  );
}

function Examples({ say }: { say: string[] }) {
  return (
    <ul className="flex flex-col gap-2 text-xl text-muted">
      {say.map((one) => (
        <li key={one}>“{one}”</li>
      ))}
    </ul>
  );
}

/** Before the first try, and after one that led to nothing. */
function Ask({ card }: { card: Card | null }) {
  const words = useWords();
  const t = words.tell;
  const unknown = card?.outcome === "unknown";
  return (
    <div className="flex flex-1 flex-col justify-center gap-4">
      <Heading>
        {unknown
          ? t.unknown(card.word ?? "")
          : card?.outcome === "one_thing"
            ? t.one
            : card?.outcome === "not_here"
              ? t.notHere
              : card
                ? t.missed
                : t.title}
      </Heading>
      {card?.said && <p className={hint}>{words.calendar.said(card.said)}</p>}
      {unknown ? (
        <Link href="/people" className={secondary}>
          {words.nav.people}
        </Link>
      ) : (
        <Examples say={[t.sayCall, t.sayRemind, t.sayLast]} />
      )}
    </div>
  );
}

type FoundProps = Props & { card: Card; onWho: (person: Someone) => void; onAgain: () => void };

function Found({ card, suggestion, onWho, onAgain, onClose }: FoundProps) {
  const words = useWords();
  const t = words.tell;
  const today = suggestion && asSomeone(suggestion.person);
  const again = (
    <button type="button" onClick={onAgain} className={quiet}>
      {t.again}
    </button>
  );

  function page(heading: React.ReactNode, buttons: React.ReactNode, text?: React.ReactNode) {
    return (
      <>
        <div className="flex flex-1 flex-col justify-center gap-4">
          {heading}
          {text}
        </div>
        <div className="flex flex-col gap-3">
          {buttons}
          {again}
        </div>
      </>
    );
  }

  const suggested = () =>
    suggestion && today
      ? page(
          <Heading>{words.today.call(today.name)}</Heading>,
          <CallThem person={today} />,
          <p className="text-2xl">{suggestion.why}</p>,
        )
      : page(<Heading>{words.today.caughtUp}</Heading>, null);

  if (card.outcome === "danger") {
    return (
      <div data-urgent className="flex flex-1 flex-col gap-6">
        {page(
          <Heading red>{t.danger}</Heading>,
          <a href="tel:112" className={danger}>
            {words.help.call112}
          </a>,
        )}
      </div>
    );
  }

  if (card.outcome === "who") {
    return (
      <Who card={card} onShow={onWho} onSaved={onClose}>
        {again}
      </Who>
    );
  }

  const { page: to, person } = card;
  if (card.outcome === "by_hand" || card.task === "open") {
    const names = {
      today: words.nav.today,
      calendar: words.nav.calendar,
      week: words.family.weekTitle,
      people: words.nav.people,
      person: person?.name ?? words.nav.people,
      settings: words.nav.settings,
      voice: words.voice.title,
      guide: words.guide.title,
    };
    if (!to) return null;
    return page(
      <Heading>{card.outcome === "by_hand" ? t.here : names[to]}</Heading>,
      to === "today" ? ( // it is this page, so a link would go nowhere
        <button type="button" onClick={() => onClose()} className={primary}>
          {names[to]}
        </button>
      ) : (
        <Link href={pathOf(to, person)} className={primary}>
          {names[to]}
        </Link>
      ),
    );
  }

  switch (card.task) {
    case "remind":
      return <Remind card={card} onCancel={onAgain} />;
    case "call":
      return (
        person &&
        page(
          <Heading>{person.cannot_ring ? words.ring.cannotCall(person.name) : t.call(person.name)}</Heading>,
          <CallThem person={person} />,
          person.beside && <p className={hint}>{person.beside}</p>,
        )
      );
    case "last_time":
      return person && <LastTime person={person}>{again}</LastTime>;
    case "talked":
      return (
        person &&
        page(
          <Heading>{words.today.didYouTalk(person.name)}</Heading>,
          <Note task="talked" person={person} onSaved={onClose}>
            {words.today.weTalked}
          </Note>,
          person.beside && <p className={hint}>{person.beside}</p>,
        )
      );
    case "not_today": {
      const who = person ?? today; // without a name it is about the suggestion
      if (!who) return null;
      return page(
        <Heading>{t.notToday(who.name)}</Heading>,
        <Note task="not_today" person={who} onSaved={onClose}>
          {words.today.notToday}
        </Note>,
      );
    }
    case "suggest":
      return suggested();
    default:
      return page(
        <Heading>{t.you}</Heading>,
        <Link href="/tour" className={secondary}>
          {t.tour}
        </Link>,
        <Examples
          say={[
            t.sayCall,
            t.sayRemind,
            t.saySuggest,
            t.sayLast,
            t.sayTalked,
            t.sayNotToday,
            t.sayOpen,
          ]}
        />,
      );
  }
}

/** Opens the ordinary page for a call, or says why there is none. */
function CallThem({ person }: { person: Someone }) {
  const words = useWords();
  if (!person.cannot_ring) {
    return (
      <Link href={callPath(person)} className={primary}>
        {words.tell.yesCall}
      </Link>
    );
  }
  return (
    <>
      <p className="text-xl">{words.whyNot[person.cannot_ring]}</p>
      <Link href={`/people/${person.id}`} className={secondary}>
        {person.name}
      </Link>
    </>
  );
}

/** Saves by the route of an ordinary button, and says what was noted, and about whom. */
function useSave(onSaved: (noted: string) => void) {
  const { tell: t } = useWords();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function save(task: keyof typeof SAVED_AT, person: Someone) {
    setBusy(true);
    setFailed(false);
    try {
      await api(saveAt(task, person), { method: "POST" });
      onSaved(task === "talked" ? t.notedTalked(person.name) : t.notedNotToday(person.name));
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }
  return { busy, failed, save };
}

function DidntSave() {
  const words = useWords();
  return (
    <p role="alert" className="text-xl text-danger">
      {words.didntSave}
    </p>
  );
}

type NoteProps = {
  task: keyof typeof SAVED_AT;
  person: Someone;
  onSaved: (noted: string) => void;
  children: string;
};

/** One press that saves something. */
function Note({ task, person, onSaved, children }: NoteProps) {
  const { busy, failed, save } = useSave(onSaved);
  return (
    <>
      {failed && <DidntSave />}
      <button type="button" disabled={busy} onClick={() => save(task, person)} className={primary}>
        {children}
      </button>
    </>
  );
}

type WhoProps = {
  card: Card;
  onShow: (person: Someone) => void;
  onSaved: (noted: string) => void;
  children: React.ReactNode;
};

/**
 * Asks who is meant. The press is the user's own word, so it does the thing at once, without a second
 * card, unless it can't be taken back. One person is asked about with the task in the question, and
 * never looks certain.
 */
function Who({ card, onShow, onSaved, children }: WhoProps) {
  const words = useWords();
  const t = words.tell;
  const router = useRouter();
  const { busy, failed, save } = useSave(onSaved);
  const { task, word } = card;
  // The practice person can't be put aside for today.
  const fits = (one: Pick<Someone, "is_practice">) => !(task === "not_today" && one.is_practice);
  const could_be = (card.could_be ?? []).filter(fits);
  const [everyone, setEveryone] = useState(could_be.length === 0 && Boolean(card.could_be?.length));

  function pick(person: Someone) {
    if (task === "call" && !person.cannot_ring) return router.push(callPath(person));
    if (task === "open") return router.push(pathOf("person", person));
    if (task === "not_today") return void save(task, person);
    onShow(person); // the filled form, the last recap, "Did you talk?", or why there can be no call
  }

  const what = {
    call: words.calendar.call,
    remind: words.calendar.remind,
    last_time: words.person.chats,
    open: words.person.chats,
    talked: words.calendar.talked,
    not_today: words.today.notToday,
    suggest: null,
    help: null,
  }[task ?? "help"];
  const list = (people: Someone[]) => <Names people={people} busy={busy} onPick={pick} />;
  const which = word ? words.family.tellWho(word) : words.family.tellWhoElse;

  function page(key: string, heading: string, buttons: React.ReactNode, about = what) {
    return (
      <Fragment key={key}>
        <div className="flex flex-1 flex-col justify-center gap-4">
          {about && <p className="text-xl font-semibold text-muted">{about}</p>}
          <Heading>{heading}</Heading>
        </div>
        <div className="flex flex-col gap-3">
          {failed && <DidntSave />}
          {buttons}
          {children}
        </div>
      </Fragment>
    );
  }

  if (everyone) {
    const others = (one: Person) =>
      fits(one) &&
      !could_be.some(({ id }) => id === one.id) &&
      !(task === "remind" && one.stopped);
    return page("everyone", words.family.tellWhoElse, <People which={others}>{list}</People>);
  }
  if (could_be.length !== 1) {
    const offered = could_be.map((one) => ({ ...one, beside: besideName(one, words) }));
    const alike = [...apart(offered, ({ beside }) => beside, []).values()].includes(null);
    return page(
      "some",
      which,
      alike ? (
        <People which={(one) => could_be.some(({ id }) => id === one.id)}>{list}</People>
      ) : (
        list(offered)
      ),
    );
  }
  const [one] = could_be;
  const other = (
    <button type="button" disabled={busy} onClick={() => setEveryone(true)} className={secondary}>
      {words.personForm.someoneElse}
    </button>
  );
  if (task === "call" && one.cannot_ring) {
    return page(
      "cannot",
      words.ring.cannotCall(one.name),
      <>
        <CallThem person={one} />
        {other}
      </>,
      null,
    );
  }
  const see = words.setupReady.see(one.name);
  const [question, yes] = {
    call: [t.call(one.name), t.yesCall],
    talked: [words.today.didYouTalk(one.name), words.today.weTalked],
    not_today: [t.notToday(one.name), words.today.notToday],
    last_time: [which, see],
    open: [which, see],
    remind: [which, one.name],
    suggest: [which, one.name],
    help: [which, one.name],
  }[task ?? "help"];
  return page(
    "one",
    question,
    <>
      <button
        type="button"
        disabled={busy}
        // "Yes, we talked" already answers the question with their name in it.
        onClick={() => (task === "talked" ? save(task, one) : pick(one))}
        className={primary}
      >
        {yes}
      </button>
      {other}
    </>,
    task === "remind" ? what : null,
  );
}

/** What stands beside a name on its button. */
function besideName({ is_practice, relation }: Pick<Someone, "is_practice" | "relation">, words: Words) {
  if (is_practice) return words.people.practice;
  return relation ? relationName(relation, words) : "";
}

type NamesProps = { people: Someone[]; busy: boolean; onPick: (person: Someone) => void };

/** A button for each. Where nothing tells two apart, their name leads to the list of people instead. */
function Names({ people, busy, onPick }: NamesProps) {
  const words = useWords();
  const same = new Set(people.filter((one) => one.beside === null).map((one) => one.name));
  return (
    <>
      {people.map(
        (one) =>
          one.beside !== null && (
            <button
              key={one.id}
              type="button"
              disabled={busy}
              onClick={() => onPick(one)}
              className={secondary}
            >
              <span className="min-w-0 wrap-anywhere">
                {one.name}
                {one.beside && <span className="font-normal text-muted"> · {one.beside}</span>}
              </span>
            </button>
          ),
      )}
      {[...same].map((name) => (
        <Link key={name} href="/people" className={secondary}>
          {name}
        </Link>
      ))}
      {people.length === 0 && (
        <Link href="/people" className={secondary}>
          {words.nav.people}
        </Link>
      )}
    </>
  );
}

type PeopleProps = {
  which: (person: Person) => boolean;
  children: (people: Someone[]) => React.ReactNode;
};

/** The user's own people to choose from, with what tells those apart who would look the same. */
function People({ which, children }: PeopleProps) {
  const words = useWords();
  const { data, failed, reload } = useLoad<Person[]>("/api/people");
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  const beside = apart(data, (one) => besideName(one, words), [
    (one) => lastTalked(one.days_since, words),
    // Someone who was only invited has no language of their own yet.
    (one) => (one.details_missing ? "" : words.callLanguages[one.language]),
  ]);
  return children(
    data.filter(which).map((one) => ({
      ...asSomeone(one),
      is_practice: one.is_practice,
      beside: beside.get(one.id),
    })),
  );
}

/** The calendar's own form, filled in. Saved, it opens the calendar on that day. */
function Remind({ card, onCancel }: { card: Card; onCancel: () => void }) {
  const words = useWords();
  const router = useRouter();
  const { data: people, failed, reload } = useLoad<Person[]>("/api/people");
  if (!people) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return (
    <>
      {card.word && (
        <p ref={goOnHere} tabIndex={-1} className="text-xl outline-none">
          {words.tell.unknown(card.word)}
        </p>
      )}
      <ReminderForm
        draft={{ ...EMPTY, ...card.draft, said: card.said }}
        people={people.filter((person) => !person.stopped)}
        onDone={(day) => router.push(day ? `/calendar?day=${day}` : "/calendar")}
        onCancel={onCancel}
      />
    </>
  );
}

type Past = { recaps: (Recap & { created_at: string; is_sample: boolean })[] };

/** Their last recap, as their own page shows it. Never read aloud: others may be near. */
function LastTime({ person, children }: { person: Someone; children: React.ReactNode }) {
  const words = useWords();
  const { data, failed, reload } = useLoad<Past>(`/api/people/${person.id}`);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  const last = data.recaps[0];
  return (
    <>
      <div className="flex flex-1 flex-col gap-4">
        <Heading>{person.name}</Heading>
        {!last && <p className="text-xl">{words.tell.noRecap}</p>}
        {last && (
          <>
            <p className={hint}>
              {dayAndMonth(new Date(last.created_at), words)}
              {last.is_sample && ` · ${words.person.sample}`}
            </p>
            <RecapBody recap={last} person={person.name} past />
          </>
        )}
      </div>
      <div className="flex flex-col gap-3">
        <Link href={`/people/${person.id}`} className={secondary}>
          {words.setupReady.see(person.name)}
        </Link>
        {children}
      </div>
    </>
  );
}
