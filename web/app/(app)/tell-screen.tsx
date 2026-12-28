"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, useEffect, useRef, useState } from "react";
import { Chevron } from "@/components/chevron";
import { LoadFailed } from "@/components/load-failed";
import { Loading } from "@/components/loading";
import { type Recap, RecapBody } from "@/components/recap-body";
import { Record } from "@/components/record";
import { useMe, useWords } from "@/components/screens";
import { ApiError, api, useLoad } from "@/lib/api";
import { type Done, doIt, keepLate, whatToDo } from "@/lib/at-once";
import { EMPTY } from "@/lib/calendar";
import { goesOnAfter } from "@/lib/elephant-open";
import { hush, say, unlock } from "@/lib/elephant-voice";
import { goOnHere } from "@/lib/focus";
import { hearYes } from "@/lib/hear-yes";
import { lateHelp } from "@/lib/late";
import { lastTalked, type Person, relationName } from "@/lib/people";
import { closed, pressed, shows } from "@/lib/tally";
import {
  apart,
  asSomeone,
  type Card,
  callPath,
  chosen,
  hisAnswer,
  lineFor,
  mayListen,
  pathOf,
  SAVED_AT,
  saveAt,
  type Someone,
} from "@/lib/tell";
import { dayAndMonth, ownZone } from "@/lib/times";
import { back, danger, hint, primary, quiet, secondary, title } from "@/lib/ui";
import type { Words } from "@/lib/words";
import { ReminderForm } from "./calendar/reminder-form";
import { Chat, type Exchange, withOne } from "./tell-chat";
import { DoneScreen, inOurWords, Say } from "./tell-done";
import { Listen } from "./tell-listen";
import { Wrong } from "./tell-wrong";

const SECONDS = 20; // one sentence. The server takes 30

type Suggested = { person: Person; why: string };
type Props = {
  /** Who to call today, and why. */
  suggestion: Suggested | null;
  /** Back to Today. `noted` says what was saved, and about whom. */
  onClose: (noted?: string) => void;
  /** What was said here since Today was opened. Today has it, so it goes when they leave. */
  chat: Exchange[];
  onChat: (change: (chat: Exchange[]) => Exchange[]) => void;
  /** He is open over another page, and listens again after each answer (`tell-listen.tsx`). */
  stays?: boolean;
};

/**
 * The user says what to do, and sees what was understood. Looking and opening a page go straight
 * through. Whatever calls, saves or changes something waits for a press, and goes the ordinary way.
 * Asked who is meant, the press on a name is that press, except for "we talked": it can't be taken
 * back, so it is confirmed once with the name in the question.
 *
 * With `tell_speaks` he also says it aloud. Then a complete reminder and "not today" are done at once,
 * with Undo, and "Call Mammi now?" can be answered with a spoken yes, which opens the page that the
 * press opens. He only speaks about what is on the screen already.
 *
 * With `stays` he is open over the other pages (`components/elephant-panel.tsx`). Then a page opens
 * behind him while he answers, and he goes on listening unless something waits for a press.
 */
export function TellScreen({ suggestion, onClose, chat, onChat, stays }: Props) {
  const words = useWords();
  const t = words.tell;
  const router = useRouter();
  const [card, setCard] = useState<Card | null>(null);
  const [found, setFound] = useState<Card | null>(null); // the same as the server sent it
  const [turn, setTurn] = useState(0); // each answer is read aloud, also the same one twice
  const [unsure, setUnsure] = useState(false); // nobody listened, so danger may have been missed
  const here = useRef(true);
  // Whom "not today" is about: the page asks for Today again every half minute, and by then it may
  // suggest someone the user hasn't seen.
  const [seen, setSeen] = useState<Suggested | null>(suggestion);
  const canWait = seen && !seen.person.is_practice;
  const speaks = useMe()?.tell_speaks ?? false;
  const [done, setDone] = useState<Done | null>(null); // without a press
  const [failed, setFailed] = useState(false); // that
  const [aside, setAside] = useState<"listening" | "checking" | "noYes" | null>(null);
  const missed = useRef(0); // in a row
  const saidWrong = useRef(false); // then a yes is about something else, until the next sentence

  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false; // an answer that comes late opens nothing
    };
  }, []);

  // Only what became of it is counted. A suggestion that there isn't has nothing to press.
  // Nor has a page that he has opened already.
  const nothingToPress = (card?.task === "suggest" && !seen) || (stays && isOpened(card));
  useEffect(() => shows(nothingToPress ? null : card), [card, nothingToPress]);
  useEffect(() => closed, []);

  // After it is on the screen, so 112 is there before any sound is fetched.
  useEffect(() => {
    if (!speaks || !card) return;
    let here = true;
    async function answer(card: Card) {
      if (saidWrong.current && mayListen(card)) return;
      const line = failed
        ? ({ line: "didnt_save" } as const)
        : stays && isOpened(card)
          ? ({ line: "on_screen" } as const)
          : lineFor(card, seen && asSomeone(seen.person));
      const heard = line !== null && (await say(line));
      // Without the question, a yes would answer nothing.
      if (!here || !heard || failed || !mayListen(card) || !card.person) return;
      // It fails only before anything was heard, as when the microphone is refused.
      const found = await hearYes(
        card.person.id,
        (step) => here && !saidWrong.current && setAside(step),
        () => saidWrong.current,
      ).catch(() => null);
      // They have gone on to something else, here or on another page. 112 still shows.
      if (!here) return found ? lateHelp(found.answer === "danger", found.checked) : undefined;
      setAside(null);
      if (!found) return;
      if (found.answer === "danger") return setCard({ outcome: "danger", checked: true });
      if (found.checked && found.answer === "yes") {
        pressed();
        return router.push(callPath(card.person));
      }
      // "No, call Ravi": he stays open, so it may be the next thing they want.
      if (stays && found.clip && !saidWrong.current) {
        setAside("checking");
        const next = await ask(found.clip).catch(() => null);
        if (!here) return next ? lateHelp(next.outcome === "danger", next.checked) : undefined;
        setAside(null);
        if (next && next.outcome !== "missed") return take.current(next);
      }
      if (!saidWrong.current) setAside("noYes");
      // Then 112 is shown, and said. A new card, so nothing listens again.
      if (!found.checked) return setCard({ ...card, checked: false });
      if (saidWrong.current) return;
      void say({ line: "no_yes" });
    }
    void answer(card);
    return () => {
      here = false;
      setAside((now) => (now === "noYes" ? now : null)); // that stays, also beside 112
      hush();
    };
  }, [speaks, card, seen, failed, router, stays]);

  function remember({ told }: Card, answer: string | null) {
    if (told && answer) onChat((before) => withOne(before, { told, answer }));
  }

  function show(found: Card) {
    remember(found, hisAnswer(found, seen && asSomeone(seen.person), words));
    setTurn((now) => now + 1);
    setAside(null);
    if (found.outcome === "card" && found.task === "suggest") setSeen(suggestion); // it is shown now
    // If danger couldn't be ruled out, the page doesn't open by itself: 112 has to be seen first.
    if (found.outcome === "card" && found.task === "open" && found.page && found.checked) {
      if (found.page === "today") onClose();
      else {
        router.push(pathOf(found.page, found.person));
        if (stays) setCard(found);
      }
      return;
    }
    // "Not today" is about the suggestion. The practice person can't be put aside, so there is
    // nothing to change, and Today shows what there is.
    const suggested = !found.person || found.person.id === seen?.person.id;
    if (found.task === "not_today" && found.outcome === "card" && suggested && !canWait) {
      if (found.checked) return onClose();
      return setCard({ ...found, task: "open", page: "today" });
    }
    setCard(found);
  }

  /** What needs no press. If it can't be saved, the card is shown and waits for one. */
  async function doNow(doing: NonNullable<ReturnType<typeof whatToDo>>, found: Card) {
    try {
      const did = await doIt(doing);
      if (!here.current) return keepLate(did);
      setCard(null);
      setTurn((now) => now + 1);
      setDone(did);
      remember(found, did.text ?? inOurWords(did, words));
    } catch {
      if (!here.current) return;
      setFailed(true);
      show(found);
    }
  }

  /** "That's wrong": a yes from now on answers another question. */
  function notThat() {
    saidWrong.current = true;
    setAside(null);
    // Once he listens, `hearYes` ends it: a call for help may have been said already.
    if (aside !== "listening" && aside !== "checking") hush();
  }

  async function understood(found: Card) {
    missed.current = found.outcome === "missed" ? missed.current + 1 : 0;
    setFailed(false);
    setDone(null);
    setFound(found);
    const doing = speaks && whatToDo(found, canWait ? asSomeone(seen.person) : null);
    if (doing) await doNow(doing, found);
    else show(found);
  }
  const take = useRef(understood);
  useEffect(() => {
    take.current = understood;
  });

  /** What `Listen` has heard. */
  async function heard(clip: Blob | null) {
    closed(); // whatever the card was, they have gone on
    if (clip) return send(clip);
    setUnsure(true);
    show({ outcome: "missed", checked: false });
  }

  async function send(clip: Blob) {
    setUnsure(false);
    saidWrong.current = false;
    try {
      const found = await ask(clip);
      if (!here.current) {
        lateHelp(found.outcome === "danger", found.checked);
        return;
      }
      await understood(found);
    } catch (reason) {
      if (!here.current) {
        lateHelp(false, false);
        return;
      }
      setUnsure(true);
      // `Record` has words for a limit and for a clip that can't be used.
      if (reason instanceof ApiError && [422, 429].includes(reason.status)) throw reason;
      show({ outcome: "missed", checked: false });
    }
  }

  function again() {
    closed();
    setFound(null);
    setDone(null);
    setFailed(false);
    setCard(null);
  }

  // The card of an earlier sentence says nothing about one that nobody could check.
  const checked = !unsure && (card?.checked ?? true);
  // Where someone may need help, nothing else is said or asked.
  const calm = checked && card?.outcome !== "danger";
  const record = (
    <Record
      atOnce
      seconds={SECONDS}
      start={words.moment.say}
      save={words.save}
      saving={words.oneMoment}
      onSave={send}
      onStart={speaks ? unlock : undefined}
    />
  );
  // "Call Mammi now?" listens for its own answer first. A refused sentence, as at the daily limit, is
  // told by `Listen` too, beside 112.
  const goesOn = stays && (calm || unsure) && (!card || goesOnAfter(card) || (mayListen(card) && aside === "noYes"));
  const listen = goesOn && (
    <Listen key={turn} onSaid={heard} waits={missed.current > 1} otherwise={record} />
  );
  return (
    <div className="flex flex-1 flex-col gap-6">
      {!stays && (
        <button type="button" onClick={() => onClose()} className={`${back} self-start`}>
          <Chevron back />
          {words.nav.today}
        </button>
      )}
      {/* Before the card, which may be longer than the screen. */}
      <div role="alert" className="empty:hidden">
        {!checked && (
          <a href="tel:112" className={`${secondary} text-balance text-danger`}>
            {t.inDanger}
          </a>
        )}
        {failed && <DidntSave />}
      </div>
      {calm && (
        <Chat
          chat={chat}
          now={found?.told}
          open={card !== null || done !== null}
          shown={card?.said !== undefined}
        />
      )}
      {done ? (
        <DoneScreen done={done} onAgain={again}>
          {listen || undefined}
        </DoneScreen>
      ) : card && !["missed", "one_thing", "unknown", "not_here"].includes(card.outcome) ? (
        <Found
          key={turn}
          card={card}
          suggestion={seen}
          speaks={speaks}
          aside={aside && (aside === "checking" ? words.oneMoment : t[aside])}
          onWho={(person) => show(chosen(card, person))}
          onAgain={again}
          onClose={onClose}
          opened={stays && isOpened(card)}
          listen={listen}
        />
      ) : (
        <>
          <Ask key={card ? turn : 0} card={card} />
          {listen || record}
        </>
      )}
      {calm && found && (
        <Wrong key={found.told?.ticket ?? found.told?.text} card={found} onPress={notThat} />
      )}
    </div>
  );
}

const ask = (clip: Blob) =>
  api<Card>(`/api/tell?timezone=${encodeURIComponent(ownZone())}`, { method: "POST", body: clip });

/** A page that opens by itself, without a press. */
const isOpened = (card: Card | null) =>
  card?.outcome === "card" && card.task === "open" && card.checked && card.page !== undefined;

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
        // The longest one only at first: after a try, "That's wrong" needs the room.
        <Examples say={card ? [t.sayCall, t.sayLast] : [t.sayCall, t.sayRemind, t.sayLast]} />
      )}
    </div>
  );
}

type FoundProps = Pick<Props, "suggestion" | "onClose"> & {
  card: Card;
  speaks: boolean;
  /** Beside "Call Mammi?": that he listens, that it is being checked, or that he heard no yes. */
  aside: string | null;
  onWho: (person: Someone) => void;
  onAgain: () => void;
  /** The page is behind him already. */
  opened?: boolean;
  /** In the place of "Say something else": he listens already. */
  listen?: React.ReactNode;
};

function Found({ card, suggestion, speaks, aside, onWho, onAgain, onClose, opened, listen }: FoundProps) {
  const words = useWords();
  const t = words.tell;
  const today = suggestion && asSomeone(suggestion.person);
  const again = listen || (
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
    if (opened) return page(<Heading>{names[to]}</Heading>, null);
    return page(
      <Heading>{card.outcome === "by_hand" ? t.here : names[to]}</Heading>,
      to === "today" ? ( // it is this page, so a link would go nowhere
        <button
          type="button"
          onClick={() => {
            pressed();
            onClose();
          }}
          className={primary}
        >
          {names[to]}
        </button>
      ) : (
        <Link href={pathOf(to, person)} onClick={pressed} className={primary}>
          <span className="min-w-0 wrap-anywhere">{names[to]}</span>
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
          <>
            {person.beside && <p className={hint}>{person.beside}</p>}
            {/* There from the start, or a screen reader wouldn't say what appears in it. */}
            {speaks && (
              <p role="status" className="min-h-7 text-xl">
                {aside}
              </p>
            )}
          </>,
        )
      );
    case "last_time":
      return (
        person && (
          <LastTime person={person} speaks={speaks && card.checked}>
            {again}
          </LastTime>
        )
      );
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
      <Link href={callPath(person)} onClick={pressed} className={primary}>
        {words.tell.yesCall}
      </Link>
    );
  }
  return (
    <>
      <p className="text-xl">{words.whyNot[person.cannot_ring]}</p>
      <Link href={`/people/${person.id}`} onClick={pressed} className={secondary}>
        <span className="min-w-0 wrap-anywhere">{person.name}</span>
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
    pressed();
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
    // The others are counted when they are saved, or on the card that comes next.
    if (task === "last_time" || task === "open" || (task === "call" && !person.cannot_ring)) pressed();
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
        <span className="min-w-0 wrap-anywhere">{yes}</span>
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
        <Link key={name} href="/people" onClick={pressed} className={secondary}>
          <span className="min-w-0 wrap-anywhere">{name}</span>
        </Link>
      ))}
      {people.length === 0 && (
        <Link href="/people" onClick={pressed} className={secondary}>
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
        onDone={(day) => {
          pressed();
          router.push(day ? `/calendar?day=${day}` : "/calendar");
        }}
        onCancel={onCancel}
      />
    </>
  );
}

type LastTimeProps = { person: Someone; speaks: boolean; children: React.ReactNode };
type Past = { recaps: (Recap & { created_at: string; is_sample: boolean })[] };

/** Their last recap, as their own page shows it. Never read aloud: others may be near. */
function LastTime({ person, speaks, children }: LastTimeProps) {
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
            {speaks && <Say line="on_screen" />}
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
          <span className="min-w-0 wrap-anywhere">{words.setupReady.see(person.name)}</span>
        </Link>
        {children}
      </div>
    </>
  );
}
