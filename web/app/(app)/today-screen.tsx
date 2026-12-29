"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Avatar } from "@/components/avatar";
import { boxed, Column, Columns, sheet } from "@/components/columns";
import { FamilyCallLine } from "@/components/family-call-line";
import { LoadFailed } from "@/components/load-failed";
import { GoodToday } from "@/components/good-today";
import { Hello } from "@/components/hello";
import { Loading } from "@/components/loading";
import { LongCallsNow } from "@/components/long-calls-now";
import { NotificationOffer } from "@/components/notifications";
import { OnTheLineNow, OnTheLineSaid, useOnTheLine } from "@/components/on-the-line";
import { OtherCalls } from "@/components/other-calls";
import { ReadyToTalk } from "@/components/ready-to-talk";
import { Answers } from "@/components/voice-message";
import { useMe, useWords } from "@/components/screens";
import { StrangersToday } from "@/components/stranger-calls";
import { TourOffer } from "@/components/tour-offer";
import { WordsKept } from "@/components/words-kept";
import { api, useLoad } from "@/lib/api";
import { DID, keepLate } from "@/lib/at-once";
import { whenText } from "@/lib/calendar";
import { closeElephant } from "@/lib/elephant-open";
import { langOf } from "@/lib/languages";
import { because, type Today } from "@/lib/today";
import { danger, hint, primary, quiet, secondary, title } from "@/lib/ui";
import type { Exchange } from "./tell-chat";
import { LateDone } from "./tell-done";
import { TellScreen } from "./tell-screen";

// On a wide screen the greeting and emergencies go over both columns, and who to call is on the left.
// What is written before it, and what comes after it, are on the right. The last row takes what is
// left over. The offer to show the app around waits at the end.
const ROWS = "wide:grid-rows-[auto_auto_auto_auto_1fr]";
const FIRST = "wide:col-span-2 wide:row-start-1 wide:not-empty:pb-8";
const WHO = "wide:col-start-1 wide:row-span-4 wide:row-start-2";
const BESIDE = "wide:col-start-2 wide:row-start-2 wide:not-empty:pb-8";
const BELOW = "wide:col-start-2 wide:row-start-3 wide:not-empty:pb-8";
const LAST = "wide:col-start-2 wide:row-start-4";

const REFRESH_MS = 30_000; // an emergency on a call shows up here too

export function TodayScreen() {
  const words = useWords();
  const t = words.today;
  const { data, failed, reload } = useLoad<Today>("/api/today");
  const onTheLine = useOnTheLine();
  const [calling, setCalling] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [telling, setTelling] = useState<"no" | "now" | "done">("no");
  const [noted, setNoted] = useState<string>(); // what the elephant was told, and about whom
  const [chat, setChat] = useState<Exchange[]>([]); // with him. Nowhere else, so it goes with the page
  const router = useRouter();
  const me = useMe();
  const stays = me?.tell_stays; // then he has one button on every page, and none here
  const settingUp = data?.setup === "open" && data.suggestion?.reason !== "emergency";

  useEffect(() => {
    if (settingUp) router.replace("/setup");
  }, [settingUp, router]);

  useEffect(() => {
    const timer = setInterval(reload, REFRESH_MS);
    window.addEventListener("focus", reload);
    window.addEventListener(DID, reload);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", reload);
      window.removeEventListener(DID, reload);
    };
  }, [reload]);

  // Someone who may need help comes before anything the user is telling him.
  const helpFirst = data?.suggestion?.reason === "emergency" || onTheLine.help.length > 0;
  useEffect(() => {
    if (helpFirst) closeElephant();
  }, [helpFirst]);

  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;

  if (settingUp) return <Loading />;

  const { suggestion, next_up } = data;
  // Someone who may need help comes first, also while the user is telling the elephant something.
  if (telling === "now" && !helpFirst) {
    return (
      <TellScreen
        suggestion={suggestion && { person: suggestion.person, why: because(suggestion, words) }}
        onClose={(saved) => {
          setNoted(saved);
          setTelling("done");
          setCalling(false);
          reload();
        }}
        chat={chat}
        onChat={setChat}
      />
    );
  }
  const hello = (
    <>
      <Hello
        onTell={
          stays
            ? undefined
            : () => {
                keepLate(null);
                setTelling("now");
              }
        }
        again={telling !== "no"}
      />
      <LateDone
        onChange={reload}
        onUndone={() => {
          setNoted(words.tell.undone);
          reload();
        }}
      />
      {noted && (
        <p role="status" className="text-xl wrap-anywhere">
          {noted}
        </p>
      )}
      {me && <WordsKept me={me} />}
    </>
  );
  const unfinished = data.setup === "paused" && (
    <Link
      href="/setup"
      className="rounded-2xl border-2 border-foreground/20 px-5 py-4 text-xl font-semibold"
    >
      {t.finishSetup}
    </Link>
  );
  const planned = data.reminders.length > 0 && (
    <ul className={`flex flex-col gap-2 rounded-2xl border-2 border-foreground/20 px-5 py-4 ${boxed}`}>
      {data.reminders.map((entry) => (
        <li key={entry.reminder?.id} className="text-xl">
          <span className="font-semibold">{entry.name}</span>
          {whenText(entry, words) && (
            <span className="text-muted"> · {whenText(entry, words)}</span>
          )}
          {entry.reminder?.note && <p>{entry.reminder.note}</p>}
        </li>
      ))}
    </ul>
  );
  if (!suggestion) {
    return (
      <div className="flex flex-col gap-4 wide:block">
        <OnTheLineSaid {...onTheLine} />
        <OtherCalls>
          {({ urgent, rang, others }) => (
            <Columns className={ROWS}>
              <Column className={FIRST}>
                {hello}
                <OnTheLineNow people={onTheLine.help} />
                {urgent}
                <StrangersToday />
                <LongCallsNow />
                <OnTheLineNow people={onTheLine.on} />
              </Column>
              <Column className={LAST}>{data.setup === "done" && <TourOffer />}</Column>
              <Column className={BESIDE}>
                {rang}
                <ReadyToTalk people={data.ready} />
                <Answers />
              </Column>
              <Column className={`${WHO} ${sheet} wide:items-start`}>
                <h1 className={title}>{t.caughtUp}</h1>
                {next_up && (
                  <p className="text-xl text-muted">{t.nextUp(next_up.name, next_up.in_days)}</p>
                )}
                <Link href="/people" className={quiet}>
                  {t.callAnyway}
                </Link>
              </Column>
              <Column className={BELOW}>
                {planned}
                {others}
                <FamilyCallLine />
                {data.setup === "done" && <NotificationOffer />}
                {unfinished}
              </Column>
            </Columns>
          )}
        </OtherCalls>
      </div>
    );
  }

  const { person, question } = suggestion;
  const urgent = suggestion.reason === "emergency";
  const is_practice = person.is_practice && !urgent;

  async function send(action: "talked" | "not-today") {
    setBusy(true);
    setError(false);
    setTelling("no");
    setNoted(undefined); // it was about something else
    keepLate(null);
    try {
      await api(`/api/people/${person.id}/${action}`, { method: "POST" });
      setCalling(false);
      reload();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  const who = (
    <>
      <div
        data-tour="who"
        className="flex flex-1 flex-col justify-center gap-4"
        aria-live="polite"
      >
        <span className="hidden wide:block">
          <Avatar id={person.id} name={person.name} />
        </span>
        <h1 className={`${title} wrap-anywhere ${urgent ? "text-danger" : ""}`}>
          {calling
            ? t.didYouTalk(person.name)
            : urgent
              ? t.mayNeedHelp(person.name)
              : t.call(person.name)}
        </h1>
        <p className="text-2xl">
          {calling ? t.callThem : because(suggestion, words)}
        </p>
        {error && <p className="text-xl text-danger">{words.didntSave}</p>}
      </div>

      {calling ? (
        <div className="flex flex-col gap-3">
          <button type="button" disabled={busy} onClick={() => send("talked")} className={primary}>
            {t.weTalked}
          </button>
          <button type="button" onClick={() => setCalling(false)} className={secondary}>
            {t.noAnswer}
          </button>
        </div>
      ) : (
        <div
          data-tour="call"
          className="flex flex-col gap-3 wide:grid wide:grid-cols-[repeat(auto-fit,minmax(max(13rem,40%),1fr))]"
        >
          {/* Nobody can be rung on a phone in a practice. */}
          {!is_practice && (
            <button
              type="button"
              onClick={() => setCalling(true)}
              className={urgent ? danger : primary}
            >
              {t.callMyself}
            </button>
          )}
          {!urgent &&
            (person.cannot_ring ? (
              <p className={`${hint} py-2 text-center wide:col-span-full`}>
                {words.whyNot[person.cannot_ring]}{" "}
                {(person.cannot_ring === "no_consent" ||
                  person.cannot_ring === "may_have_stopped") && (
                  <Link href={`/people/${person.id}`} className="underline underline-offset-4">
                    {!person.is_adult || person.may_have_stopped
                      ? t.noteTheirYes
                      : person.invited
                        ? words.account.invited
                        : words.account.inviteShort}
                  </Link>
                )}
              </p>
            ) : (
              <Link
                href={`/ring?person=${person.id}`}
                className={is_practice ? primary : secondary}
              >
                {is_practice ? words.practiceCall : words.sendLink}
              </Link>
            ))}
          {is_practice ? (
            <Link href="/people/new" className={secondary}>
              {t.addReal}
            </Link>
          ) : (
            !urgent && (
              <button
                type="button"
                disabled={busy}
                onClick={() => send("not-today")}
                className={`${quiet} wide:col-span-full`}
              >
                {t.notToday}
              </button>
            )
          )}
        </div>
      )}
      {/* Below the buttons, so that they are in view without scrolling. */}
      {((question && !urgent) || (!calling && !urgent && !is_practice)) && (
        <div className="flex flex-col gap-4">
          {question && !urgent && (
            <div className="border-l-4 border-accent pl-4">
              <p lang={langOf(question)} className="text-2xl font-semibold">
                {question}
              </p>
              {words.translated && <p className={hint}>{words.translated}</p>}
            </div>
          )}
          {!calling && !urgent && !is_practice && <GoodToday person={person} />}
        </div>
      )}
    </>
  );

  return (
    <>
      <OnTheLineSaid {...onTheLine} />
      <OtherCalls>
        {({ urgent: help, rang, others }) => (
          <Columns className={ROWS}>
            <Column className={FIRST}>
              {!urgent && hello}
              <OnTheLineNow people={onTheLine.help} />
              {help}
              <StrangersToday />
              <LongCallsNow />
              {!urgent && <OnTheLineNow people={onTheLine.on} />}
            </Column>
            <Column className={LAST}>
              {!urgent && !calling && data.setup === "done" && <TourOffer />}
            </Column>
            <Column className={BESIDE}>
              {/* Someone who may need help comes before what others answered. */}
              {!urgent && rang}
              {!urgent && <ReadyToTalk people={data.ready} />}
              {!urgent && <Answers />}
            </Column>
            <Column className={`${WHO} ${sheet} ${urgent ? "wide:border-2 wide:border-danger" : ""}`}>{who}</Column>
            <Column className={BELOW}>
              {urgent && <OnTheLineNow people={onTheLine.on} />}
              {urgent && <Answers />}
              {urgent && <ReadyToTalk people={data.ready} />}
              {urgent && rang}
              {others}
              {!urgent && planned}
              {!urgent && !calling && <FamilyCallLine />}
              {!urgent && data.setup === "done" && <NotificationOffer />}
              {!urgent && unfinished}
            </Column>
          </Columns>
        )}
      </OtherCalls>
    </>
  );
}
