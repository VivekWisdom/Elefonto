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
import { ApiError, api, limitReached, useLoad } from "@/lib/api";
import { type Done, doIt, isHisOwn, keepLate, takeBack, tellThePage, whatToDo } from "@/lib/at-once";
import { dayHeading, EMPTY } from "@/lib/calendar";
import { goesOnAfter, isForm } from "@/lib/elephant-open";
import { hush, say, unlock } from "@/lib/elephant-voice";
import { goOnHere } from "@/lib/focus";
import { hearYes } from "@/lib/hear-yes";
import { lateHelp } from "@/lib/late";
import { lastTalked, type Person, relationName } from "@/lib/people";
import { closed, pressed, shows } from "@/lib/tally";
import {
  apart,
  askedAbout,
  asSomeone,
  type Before,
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
import { clockText, dayAndMonth, ownZone } from "@/lib/times";
import { back, danger, hint, primary, quiet, secondary, title } from "@/lib/ui";
import type { Words } from "@/lib/words";
import { ReminderForm, saveReminder } from "./calendar/reminder-form";
import { Chat, type Exchange, withOne } from "./tell-chat";
import { DoneScreen, inOurWords, Late, Say } from "./tell-done";
import { Listen, Then } from "./tell-listen";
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
 *
 * With `tell_talks` it is a conversation: they may speak up while he does, "no, make it seven" is about
 * what he has just done, a time alone fills in an open reminder, and of two things in one sentence the
 * second comes after the first.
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
  const talks = (useMe()?.tell_talks ?? false) && stays;
  const [next, setNext] = useState<Card | null>(null); // the second thing in the same sentence
  const [earlier, setEarlier] = useState<Done | null>(null); // the first one, with Undo
  const his = useRef<string | null>(null); // what he said last
  const [done, setDone] = useState<Done | null>(null); // without a press
  const [failed, setFailed] = useState(false); // that
  const [aside, setAside] = useState<"listening" | "checking" | "noYes" | "unasked" | null>(null);
  const [missed, setMissed] = useState(0); // in a row
  const [beside, setBeside] = useState(false); // "I didn't understand" while a form stays open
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

  const take = useRef<((found: Card) => Promise<void>) | null>(null);
  useEffect(() => {
    take.current = understood;
  });

  // After it is on the screen, so 112 is there before any sound is fetched.
  useEffect(() => {
    if (!speaks || !card) return;
    let here = true;
    async function answer(card: Card) {
      const today = seen && asSomeone(seen.person);
      const asked = askedAbout(card, today);
      if (saidWrong.current && asked) return;
      const line = failed
        ? ({ line: "didnt_save" } as const)
        : stays && isOpened(card)
          ? ({ line: "on_screen" } as const)
          : lineFor(card, today);
      const heard = line !== null && (await say(line));
      // Without the question, a yes would answer nothing.
      if (!here || failed || !asked) return;
      if (!heard) return setAside("unasked");
      // It fails only before anything was heard, as when the microphone is refused.
      const found = await hearYes(
        asked.id,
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
        return router.push(callPath(asked));
      }
      // "No, call Ravi": he stays open, so it may be the next thing they want.
      if (stays && found.clip && !saidWrong.current) {
        setAside("checking");
        const next = await ask(found.clip).catch(() => null);
        if (!here) return next ? lateHelp(next.outcome === "danger", next.checked) : undefined;
        setAside(null);
        // A call without a name was an answer to him, not a new wish.
        const isAnswer = next?.checked && next.outcome === "who" && next.task === "call" && !next.could_be?.length;
        if (next && next.outcome !== "missed" && !isAnswer) return take.current?.(next);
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
    his.current = answer;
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

  async function understood(found: Card, over = false) {
    setMissed((before) => (found.outcome === "missed" ? before + 1 : 0));
    setBeside(false);
    const calm = found.checked && found.outcome !== "danger";
    if (over && calm && isHisOwn(found.told?.text ?? "", his.current)) {
      return setTurn((now) => now + 1); // he heard himself, so nothing was said
    }
    setFound(found);
    if (talks && calm && isForm(card)) {
      // The form stays, whatever wasn't understood beside it.
      if (found.outcome === "missed") {
        remember(found, hisAnswer(found, null, words));
        setTurn((now) => now + 1);
        return setBeside(true);
      }
      if (found.task === "move" && !found.was) return show(filledIn(card!, found));
    }
    if (found.task === "drop" && !found.was && found.at_once) return takeLastBack(found);
    setNext((calm && found.then) || null);
    setEarlier(null);
    setFailed(false);
    setDone(null);
    const doing = speaks && whatToDo(found, canWait ? asSomeone(seen.person) : null);
    if (doing) await doNow(doing, found);
    else show(found);
  }

  /** Undo was said or pressed, and he goes on listening. */
  function tookBack() {
    his.current = t.undone;
    setTurn((now) => now + 1);
    setFailed(false);
    setDone((now) => now && { ...now, undo: null, text: t.undone, spoken: { line: "taken_back" } });
  }

  /** "Undo that": what he has just done, or a form that isn't saved. */
  async function takeLastBack(found: Card) {
    if (!done) return again();
    try {
      await takeBack(done);
      remember(found, t.undone);
      tookBack();
    } catch {
      setFailed(true);
      setTurn((now) => now + 1);
      setDone({ ...done, spoken: { line: "didnt_save" } }); // it still stands, with Undo
    }
  }

  /** The second thing, once the first is done. The first keeps its Undo. */
  function goOnToNext() {
    if (!next) return;
    setEarlier(done);
    setNext(null);
    setDone(null);
    setFailed(false);
    const doing = speaks && whatToDo(next, canWait ? asSomeone(seen.person) : null);
    if (doing) void doNow(doing, next);
    else show(next);
  }

  /** Something was saved by a press. */
  function finish(text?: string) {
    if (next) goOnToNext();
    else onClose(text);
  }

  /** What stands here while they speak. */
  function before(): Before {
    if (!talks) return {};
    if (done?.undo) return { follows: "done", reminder_id: done.id };
    return isForm(card) ? { follows: "form", time: card?.draft?.time ?? undefined } : {};
  }

  /** What `Listen` has heard. */
  async function heard(clip: Blob | null, over: boolean) {
    closed(); // whatever the card was, they have gone on
    if (clip) return send(clip, over);
    setUnsure(true);
    show({ outcome: "missed", checked: false });
  }

  async function send(clip: Blob, over = false) {
    setUnsure(false);
    saidWrong.current = false;
    try {
      const found = await ask(clip, before());
      if (!here.current) {
        lateHelp(found.outcome === "danger", found.checked);
        return;
      }
      await understood(found, over);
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
    if (next) return goOnToNext();
    setFound(null);
    setDone(null);
    setEarlier(null);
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
  const asksToCall = speaks && card && mayListen(card, seen && asSomeone(seen.person));
  const goesOn =
    stays &&
    (calm || unsure) &&
    (!card || (asksToCall
        ? aside === "noYes" || (aside === "unasked" && goesOnAfter(card, talks))
        : goesOnAfter(card, talks)));
  const listen =
    goesOn &&
    (next && !isForm(card) ? (
      <Then key={turn} onNow={goOnToNext} />
    ) : (
      <Listen key={turn} onSaid={heard} waits={missed > 1} overHim={talks} otherwise={record} example={card ? undefined : t.example(t.sayCall)} />
    ));
  return (
    <div className="told flex flex-1 flex-col gap-6">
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
      {calm && !stays && (
        <Chat
          chat={chat}
          now={found?.told}
          open={card !== null || done !== null}
          shown={card?.said !== undefined}
        />
      )}
      {calm && beside && found && (
        <>
          <Say key={turn} line="missed" />
          <p className="text-xl">{hisAnswer(found, null, words)}</p>
        </>
      )}
      {calm && earlier && (
        <Late done={earlier} onChange={() => {}} onUndone={() => setEarlier(null)} />
      )}
      {done ? (
        <DoneScreen
          key={turn}
          done={done}
          onUndone={talks ? tookBack : undefined}
          onAgain={again}
        >
          {listen || undefined}
        </DoneScreen>
      ) : card && !["missed", "one_thing", "unknown", "not_here"].includes(card.outcome) ? (
        <Found
          key={turn}
          card={card}
          suggestion={seen}
          speaks={speaks}
          aside={!aside || aside === "unasked" ? null : (aside === "checking" ? words.oneMoment : t[aside])}
          onWho={(person) => show(chosen(card, person))}
          onAgain={again}
          onClose={finish}
          stays={stays}
          opened={stays && isOpened(card)}
          listen={listen}
        />
      ) : (
        <>
          <Ask key={`ask-${card ? turn : 0}`} card={card} stays={stays} />
          {listen || record}
        </>
      )}
      {calm && found && (
        <Wrong key={found.told?.ticket ?? found.told?.text} card={found} onPress={notThat} />
      )}
    </div>
  );
}

function ask(clip: Blob, { follows, reminder_id, time }: Before = {}) {
  const shown = time ? `&shown_at=${encodeURIComponent(time)}` : "";
  const more = `${follows ? `&follows=${follows}` : ""}${reminder_id ? `&reminder_id=${reminder_id}` : ""}${shown}`;
  return api<Card>(`/api/tell?timezone=${encodeURIComponent(ownZone())}${more}`, { method: "POST", body: clip });
}

/** The open reminder, with the name, the day or the time that they have just said. */
function filledIn(card: Card, { person, draft, told, checked }: Card): Card {
  const said = Object.fromEntries(Object.entries(draft ?? {}).filter(([, value]) => value !== null));
  return {
    ...card,
    checked,
    told,
    person: person ?? card.person,
    word: person ? undefined : card.word,
    draft: { ...card.draft, ...said },
  };
}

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

/** Over a page, where only the line that says whether he listens is shown. */
const ONE_LINE = "sr-only";

/** Before the first try, and after one that led to nothing. */
function Ask({ card, stays }: { card: Card | null; stays?: boolean }) {
  const words = useWords();
  const t = words.tell;
  const unknown = card?.outcome === "unknown";
  return (
    <div className={`flex flex-1 flex-col justify-center gap-4 ${stays && !card ? ONE_LINE : ""}`}>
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
        !stays && <Examples say={card ? [t.sayCall, t.sayLast] : [t.sayCall, t.sayRemind, t.sayLast]} />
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
  stays?: boolean;
  /** The page is behind him already. */
  opened?: boolean;
  /** In the place of "Say something else": he listens already. */
  listen?: React.ReactNode;
};

function Found({ card, suggestion, speaks, aside, onWho, onAgain, onClose, stays, opened, listen }: FoundProps) {
  const words = useWords();
  const t = words.tell;
  const today = suggestion && asSomeone(suggestion.person);
  const again = listen || (
    <button type="button" onClick={onAgain} className={quiet}>
      {t.again}
    </button>
  );

  function page(heading: React.ReactNode, buttons: React.ReactNode, text?: React.ReactNode, look = "") {
    return (
      <>
        <div className={`flex flex-1 flex-col justify-center gap-4 ${look}`}>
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

  const heard = speaks && <Heard aside={aside} />;

  const suggested = () =>
    suggestion && today
      ? page(
          <Heading>{words.today.call(today.name)}</Heading>,
          <CallThem person={today} />,
          <>
            <p className="text-2xl">{suggestion.why}</p>
            {heard}
          </>,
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
      <Who card={card} onShow={onWho} onSaved={onClose} stays={stays} heard={heard}>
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
    if (opened) return page(<Heading>{names[to]}</Heading>, null, undefined, ONE_LINE); // behind him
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
    case "move":
      return (
        <Remind card={card} onCancel={onAgain} onSaved={stays ? onClose : undefined}>
          {listen}
        </Remind>
      );
    case "drop":
      return page(
        <Heading>{hisAnswer(card, null, words)}</Heading>,
        card.was && <Remove card={card} onSaved={() => onClose(t.undone)} />,
        card.was?.note && <p className="text-xl">{card.was.note}</p>,
      );
    case "call":
      return (
        person &&
        page(
          <Heading>{person.cannot_ring ? words.ring.cannotCall(person.name) : t.call(person.name)}</Heading>,
          <CallThem person={person} />,
          <>
            {person.beside && <p className={hint}>{person.beside}</p>}
            {heard}
          </>,
        )
      );
    case "last_time":
      return (
        person && (
          <LastTime person={person} speaks={speaks && card.checked} listen={listen}>
            {!listen && again}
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

/** Beside his question. There from the start, or a screen reader wouldn't say what appears in it. */
function Heard({ aside }: { aside: string | null }) {
  const { tell: t } = useWords();
  return (
    <p role="status" className={`${aside === t.listening ? "listens" : ""} min-h-7 text-xl`}>
      {aside}
    </p>
  );
}

/** Takes a reminder away, by the calendar's own route. */
function Remove({ card, onSaved }: { card: Card; onSaved: () => void }) {
  const words = useWords();
  const [state, setState] = useState<"no" | "busy" | "failed">("no");

  async function remove() {
    pressed();
    setState("busy");
    try {
      await api(`/api/reminders/${card.was?.id}`, { method: "DELETE" });
      tellThePage();
      onSaved();
    } catch {
      setState("failed");
    }
  }
  return (
    <>
      {state === "failed" && <DidntSave />}
      <button type="button" disabled={state === "busy"} onClick={remove} className={primary}>
        {words.calendar.remove}
      </button>
    </>
  );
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
  stays?: boolean;
  /** Whether he listens for a yes, or heard none. */
  heard: React.ReactNode;
  children: React.ReactNode;
};

/**
 * Asks who is meant. The press is the user's own word, so it does the thing at once, without a second
 * card, unless it can't be taken back. One person is asked about with the task in the question, and
 * never looks certain.
 */
function Who({ card, onShow, onSaved, stays, heard, children }: WhoProps) {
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
    if (task === "open" && !stays) return router.push(pathOf("person", person)); // else he shows it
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
    move: null,
    drop: null,
  }[task ?? "help"];
  const list = (people: Someone[]) => <Names people={people} busy={busy} onPick={pick} />;
  const which = word ? words.family.tellWho(word) : words.family.tellWhoElse;

  function page(key: string, heading: string, buttons: React.ReactNode, about = what) {
    return (
      <Fragment key={key}>
        <div className="flex flex-1 flex-col justify-center gap-4">
          {about && <p className="text-xl font-semibold text-muted">{about}</p>}
          <Heading>{heading}</Heading>
          {key === "one" && mayListen(card) && heard}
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
    move: [which, one.name],
    drop: [which, one.name],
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
type RemindProps = {
  card: Card;
  onCancel: () => void;
  /** Where he stays open, he goes on. Otherwise the calendar takes his place. */
  onSaved?: (noted: string) => void;
  children?: React.ReactNode;
};

function Remind({ card, onCancel, onSaved, children }: RemindProps) {
  const words = useWords();
  const router = useRouter();
  const [short, setShort] = useState(Boolean(onSaved));

  function done(day?: string) {
    pressed();
    tellThePage();
    router.push(day ? `/calendar?day=${day}` : "/calendar");
    onSaved?.(day ? `${words.tell.done} · ${dayHeading(day, words)}` : words.tell.undone);
  }
  return (
    <>
      {/* Above the form, so they can see that the microphone is on. In one place, or he would begin
          to listen anew with Change. */}
      {children}
      {short ? (
        <ReminderLine card={card} onDone={done} onChange={() => setShort(false)} />
      ) : (
        <WholeForm card={card} onCancel={onCancel} onDone={done} />
      )}
    </>
  );
}

type LineProps = { card: Card; onDone: (day: string) => void; onChange: () => void };

/** In his low box: "Ravi · Sunday · 7 PM", so that all of it can be seen while they talk. */
function ReminderLine({ card, onDone, onChange }: LineProps) {
  const words = useWords();
  const t = words.calendar;
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const draft = { ...EMPTY, ...card.draft };
  const { person_id: who, date, time, repeat, note } = draft;
  const often = repeat && (repeat === "daily" ? words.times.everyDay : t.weekly);
  const parts = [
    card.person?.name,
    date && dayHeading(date, words),
    time && clockText(time, words),
    often,
  ].filter(Boolean);

  async function save() {
    setBusy(true);
    setFailed(null);
    try {
      await saveReminder(draft);
      onDone(date!);
    } catch (reason) {
      setFailed(limitReached(reason, words) ?? words.didntSave);
      setBusy(false);
    }
  }

  return (
    <>
      <Heading>{parts.join(" · ") || t.remind}</Heading>
      {note && <p className="line-clamp-2 text-lg wrap-anywhere">{note}</p>}
      {who === null && (
        <p className="text-lg">{card.word ? words.tell.unknown(card.word) : t.chooseWho}</p>
      )}
      {!date && <p className="text-lg">{t.chooseDay}</p>}
      {failed && (
        <p role="alert" className="text-lg text-danger">
          {failed}
        </p>
      )}
      <div className="grid grid-cols-2 gap-2">
        {who !== null && date && (
          <button type="button" disabled={busy} onClick={save} className={primary}>
            {words.save}
          </button>
        )}
        <button type="button" disabled={busy} onClick={onChange} className={secondary}>
          {t.change}
        </button>
      </div>
    </>
  );
}

type WholeProps = Pick<RemindProps, "card" | "onCancel"> & { onDone: (day?: string) => void };

function WholeForm({ card, onCancel, onDone }: WholeProps) {
  const words = useWords();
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
        onDone={onDone}
        onCancel={onCancel}
      />
    </>
  );
}

type LastTimeProps = { person: Someone; speaks: boolean; listen: React.ReactNode; children: React.ReactNode };
type Past = { recaps: (Recap & { created_at: string; is_sample: boolean })[] };

/** Their last recap, as their own page shows it. Never read aloud: others may be near. */
function LastTime({ person, speaks, listen, children }: LastTimeProps) {
  const words = useWords();
  const { data, failed, reload } = useLoad<Past>(`/api/people/${person.id}`);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  const last = data.recaps[0];
  return (
    <>
      {/* Above the recap, which may be long, so they can see that the microphone is on. */}
      {listen}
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
