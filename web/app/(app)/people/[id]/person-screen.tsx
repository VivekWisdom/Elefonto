"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Avatar } from "@/components/avatar";
import { Back } from "@/components/back";
import { AskFirst } from "@/components/ask-first";
import { CallsWith } from "@/components/calls-with";
import { ChatBelow } from "@/components/chat";
import { Columns, folds, sheet } from "@/components/columns";
import { Confirm } from "@/components/confirm";
import { Fold } from "@/components/fold";
import { LoadFailed } from "@/components/load-failed";
import { type Mood, type Recap, RecapBody } from "@/components/recap-body";
import { Loading } from "@/components/loading";
import { Moments } from "@/components/moments";
import { NeedsHelp } from "@/components/needs-help";
import { useWords } from "@/components/screens";
import { SearchWords } from "@/components/search-words";
import { Thread } from "@/components/thread";
import { VoiceMessage } from "@/components/voice-message";
import { ApiError, api, useLoad } from "@/lib/api";
import { langOf } from "@/lib/languages";
import { useLookAgain } from "@/lib/look-again";
import { lastTalked, type Me, type Person, relationInside } from "@/lib/people";
import { callPage, ringsPhone } from "@/lib/phones";
import { dayAndMonth } from "@/lib/times";
import { heading, hint, primary, quiet, secondary, title } from "@/lib/ui";
import { PersonForm } from "../person-form";
import { AiCalls } from "./ai-calls";
import { AppInvite } from "./app-invite";
import { Connection, InviteFirst, invitesFirst } from "./connection";
import { OnWhatsapp } from "./on-whatsapp";
import { Remembers } from "./remembers";
import { type BetterTime, TheirTimes } from "./their-times";

// On a wide screen their name is on the left, with what has to be settled and the chat under it. The
// button to call and everything else are on the right. The last row takes what is left over.
const ROWS = "wide:grid-rows-[repeat(6,auto)_1fr]";
const MAIN = "wide:col-start-1 wide:mb-6";
const CALL = "wide:col-start-2 wide:row-start-1 wide:mb-6";
const REST = "wide:col-start-2 wide:row-span-6 wide:row-start-2";

type Detail = Person & {
  recaps: (Recap & { id: string; created_at: string; is_sample: boolean; incoming: boolean })[];
  trend: Mood[];
  better_time: BetterTime | null;
};

export function PersonScreen({ id }: { id: string }) {
  const { data: me, failed } = useLoad<Me>("/api/me");
  const [turn, setTurn] = useState(0);
  return (
    // `contents`: a long name breaks everywhere on this page, and the layout stays as it is.
    <div className="contents wrap-anywhere">
      {/* Also when we couldn't ask whether there is a chat: then the server says so. */}
      {(me ? me.can_chat : failed) && <NeedsHelp person={id} turn={turn} />}
      <OnePerson id={id} me={me} onChange={() => setTurn((now) => now + 1)} />
    </div>
  );
}

function OnePerson({ id, me, onChange }: { id: string; me: Me | null; onChange: () => void }) {
  const router = useRouter();
  const words = useWords();
  const t = words.person;
  const path = `/api/people/${encodeURIComponent(id)}`;
  const { data: person, failed, reload } = useLoad<Detail>(`${path}?beside_chat=true`);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [editing, setEditing] = useState(false);
  const [changes, setChanges] = useState(0); // to what they kept
  const [forgot, setForgot] = useState(0); // notes, recaps or messages
  const [voiced, setVoiced] = useState(0); // messages in the user's voice, which the chat shows
  useLookAgain(reload, !editing && !busy);

  if (!person) {
    if (failed instanceof ApiError && [404, 422].includes(failed.status)) {
      return (
        <div className="flex flex-1 flex-col justify-center gap-4">
          <p className="text-xl">{words.personGone}</p>
          <Link href="/people" className={secondary}>
            {words.backToPeople}
          </Link>
        </div>
      );
    }
    return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  }

  async function send(change: () => Promise<void>, then: () => void = reload) {
    setBusy(true);
    setError(false);
    try {
      await change();
      then();
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  const stories = person.recaps.flatMap((recap) =>
    recap.notes
      .filter((note) => note.kind === "story")
      .map((note) => ({ text: note.text, when: recap.created_at })),
  );

  // Whether the AI may ring their phone goes by these two, so the question starts again after an edit.
  const who = `${person.language} ${person.is_adult}`;
  const day = (iso: string) => dayAndMonth(new Date(iso), words);
  const talked = lastTalked(person.days_since, words);
  const inChat = me?.can_chat; // then the recaps are in it
  const [newest, ...older] = inChat ? [] : person.recaps;
  const sampled = person.recaps.some((recap) => recap.is_sample);
  /** What the AI remembers may have come from what was deleted, so that is read again too. */
  const forgotten = () => {
    setForgot((now) => now + 1);
    reload();
    onChange();
  };
  const body = { person: person.name, past: true, personId: person.id, onForgotten: forgotten };
  const marks = (recap: Detail["recaps"][number]) => (
    <>
      {recap.is_sample && <span className={`${hint} font-normal`}> · {t.sample}</span>}
      {recap.incoming && <span className={`${hint} font-normal`}> · {words.line.rang}</span>}
    </>
  );

  const moods = (
    <>
      <p className="text-xl">
        {person.trend
          .map((mood, i) => (i ? words.moods[mood].toLowerCase() : words.moods[mood]))
          .join(words.recap.then)}
      </p>
      <p className={hint}>{t.moodLatelyHint}</p>
    </>
  );

  return (
    <Columns className={ROWS}>
      <header className={`flex flex-col gap-1 ${MAIN} wide:grid wide:grid-cols-[auto_1fr] wide:gap-x-4`}>
        <div className="wide:col-span-2 wide:pb-3">
          <Back to="/people">{words.backToPeople}</Back>
        </div>
        <span className="hidden wide:row-span-2 wide:block wide:self-center">
          <Avatar id={person.id} name={person.name} />
        </span>
        <h1 className={title}>{person.name}</h1>
        <p className="text-xl text-muted">
          {person.is_practice
            ? t.practice(talked)
            : person.relation
              ? t.yours(relationInside(person.relation, words), talked)
              : talked}
          {person.is_sample && ` · ${t.sample}`}
        </p>
      </header>
      {error && (
        <p role="alert" className={`text-xl text-danger ${MAIN}`}>
          {words.didntSave}
        </p>
      )}

      <ChatBelow
        on={inChat}
        person={person}
        version={`${person.days_since} ${voiced}`}
        onRemoved={forgotten}
      >
        {person.may_have_stopped && (
          <section className={`flex flex-col gap-4 rounded-2xl border-2 border-danger px-5 py-4 ${MAIN} wide:bg-white`}>
            <h2 className={heading}>{t.didTheyStop}</h2>
            <p className="text-xl">{t.didTheyStopText}</p>
            <AskFirst
              key={who}
              person={person}
              again={person.consent_at !== null}
              onDone={reload}
            />
            <Confirm
              red
              ask={t.noMoreCalls}
              warning={t.noMoreCallsWarning(person.name)}
              confirm={t.noMoreCallsYes}
              busy={busy}
              onConfirm={() => send(() => api(`${path}/stopped`, { method: "POST" }), reload)}
            />
          </section>
        )}
        {!person.is_practice &&
          !person.is_sample &&
          !person.stopped &&
          !person.may_have_stopped &&
          !person.consent_at &&
          me &&
          (invitesFirst(person, me) ? (
            <div data-tour="yes" className={`flex flex-col gap-4 ${MAIN} ${sheet}`}>
              <InviteFirst person={person} me={me} />
              {/* A call by link is for someone without an account, and still needs a yes. */}
              <Fold title={t.withoutAccount}>
                <AskFirst key={who} person={person} onDone={reload} />
              </Fold>
            </div>
          ) : (
            <section data-tour="yes" className={`flex flex-col gap-4 ${MAIN} ${sheet}`}>
              <h2 className={heading}>{t.askFirst}</h2>
              <AskFirst key={who} person={person} onDone={reload} />
            </section>
          ))}

        <div className={`flex flex-col gap-3 ${CALL}`}>
          {person.cannot_ring ? (
            person.cannot_ring !== "no_consent" &&
            person.cannot_ring !== "may_have_stopped" &&
            person.connection !== "ended" && (
              <p className="text-xl">{words.whyNot[person.cannot_ring]}</p>
            )
          ) : (
            <Link href={callPage(person, me)} className={primary}>
              {person.is_practice
                ? words.practiceCall
                : person.connection === "on" || ringsPhone(person, me)
                  ? words.ring.call(person.name)
                  : words.sendLink}
            </Link>
          )}
          {person.days_since !== 0 && (
            <button
              type="button"
              disabled={busy}
              className={secondary}
              onClick={() =>
                send(
                  () => api(`${path}/talked`, { method: "POST" }),
                  () => {
                    reload();
                    onChange();
                  },
                )
              }
            >
              {t.talkedToday}
            </button>
          )}
        </div>
      </ChatBelow>

      {newest && (
        <section data-tour="recap" className={`flex flex-col gap-3 ${MAIN} ${sheet}`}>
          <h2 className={heading}>
            {day(newest.created_at)}
            {marks(newest)}
          </h2>
          <RecapBody recap={newest} {...body} callId={newest.id} />
        </section>
      )}

      <div className={`${REST} ${folds}`}>
        {!inChat && <VoiceMessage person={person} />}

        <Thread
          person={person}
          version={`${person.days_since} ${changes}`}
          samples={person.recaps
            .filter((recap) => recap.is_sample)
            .flatMap((recap) => recap.notes.map((note) => note.text))}
        />

        {!person.is_practice && !person.stopped && (
          <div data-tour="times">
            <TheirTimes
              person={person}
              better={person.better_time}
              busy={busy}
              onSave={(availability, then) =>
                send(
                  () => api(path, { method: "PATCH", json: { availability } }),
                  () => {
                    then?.();
                    reload();
                  },
                )
              }
            />
          </div>
        )}

        {!person.is_sample && (
          <>
            <Connection person={person} onDone={reload} />
            {/* Read again after a new yes or the end of a connection. A new number it reads itself. */}
            <AiCalls
              key={`${who} ${person.consent_at} ${person.connection} ${person.stopped}`}
              person={person}
              onChange={reload}
            />
            {me && ringsPhone(person, me) && !person.stopped && <OnWhatsapp person={person} />}
          </>
        )}

        {inChat && (
          <VoiceMessage person={person} inChat onSent={() => setVoiced((now) => now + 1)} />
        )}

        <Fold title={words.moment.title}>
          <Moments person={person} onChange={() => setChanges((now) => now + 1)} />
        </Fold>

        {me?.lasts_memory && person.is_adult && !person.is_practice && !person.is_sample && (
          <Remembers key={`${person.id} ${person.consent_at} ${forgot}`} person={person} />
        )}

        {person.recaps.some((recap) => recap.has_words) && <SearchWords person={person} />}

        {inChat && person.trend.length > 0 && (
          <Fold title={t.moodLately}>{moods}</Fold>
        )}

        {!inChat && (older.length > 0 || stories.length > 0 || person.trend.length > 0) && (
          <Fold title={t.chats}>
            {sampled && <p className={hint}>{t.samples}</p>}
            {person.trend.length > 0 && (
              <section className="flex flex-col gap-1">
                <h2 className={heading}>{t.moodLately}</h2>
                {moods}
              </section>
            )}

            {stories.length > 0 && (
              <section className="flex flex-col gap-3">
                <h2 className={heading}>{t.stories}</h2>
                <ul className="flex flex-col gap-3 text-xl">
                  {stories.map(({ text, when }) => (
                    <li key={text}>
                      <span lang={langOf(text)}>{text}</span>{" "}
                      <span className={hint}>{day(when)}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {older.length > 0 && (
              <section className="flex flex-col gap-2">
                {older.map((recap) => (
                  <details key={recap.id} className="border-t border-foreground/10 py-3">
                    <summary className="min-h-12 cursor-pointer text-xl font-semibold">
                      {day(recap.created_at)}
                      {marks(recap)}
                    </summary>
                    <div className="pt-3 pb-2">
                      <RecapBody recap={recap} {...body} callId={recap.id} />
                    </div>
                  </details>
                ))}
              </section>
            )}
          </Fold>
        )}

        <Fold title={words.declutter.theirSettings(person.name)}>
          {/* A practice call never rings a phone: only the user can answer it. */}
          {!person.is_practice && !person.is_sample && !person.stopped && person.connection === "none" && (
            <AppInvite person={person} />
          )}

          {me && !editing && (
            <section className="flex flex-col gap-3">
              <h2 className={heading}>{words.settings.calls}</h2>
              <p className={hint}>{words.settings.callsHint}</p>
              <CallsWith person={person} offered={me.call_languages} onSaved={reload} />
              {!person.is_practice && <p className={hint}>{words.settings.theirName}</p>}
            </section>
          )}

          {editing ? (
            <>
              <h2 className={heading}>{t.details}</h2>
              <PersonForm
                person={person}
                busy={busy}
                submit={words.save}
                onSubmit={(values) =>
                  send(
                    () => api(path, { method: "PATCH", json: values }),
                    () => {
                      setEditing(false);
                      reload();
                    },
                  )
                }
              />
              <button type="button" onClick={() => setEditing(false)} className={quiet}>
                {words.cancel}
              </button>
            </>
          ) : (
            <button type="button" onClick={() => setEditing(true)} className={secondary}>
              {t.edit}
            </button>
          )}
          {!person.is_practice &&
            person.connection === "none" &&
            person.consent_at &&
            !person.stopped &&
            !person.may_have_stopped && (
            <Confirm
              ask={t.noLongerAgrees}
              warning={t.noLongerAgreesWarning(person.name)}
              confirm={t.takeBackYes}
              busy={busy}
              onConfirm={() => send(() => api(`${path}/consent`, { method: "DELETE" }))}
            />
          )}
          <Confirm
            ask={person.is_practice ? t.startOver : t.remove(person.name)}
            warning={person.is_practice ? t.startOverWarning : t.removeWarning(person.name)}
            confirm={t.deleteEverything}
            busy={busy}
            onConfirm={() =>
              send(
                () => api(path, { method: "DELETE" }),
                () => router.push("/people"),
              )
            }
          />
        </Fold>
      </div>
    </Columns>
  );
}
