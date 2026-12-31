"use client";

import Link from "next/link";
import { useState } from "react";
import { Column, Columns, middle, sheet } from "@/components/columns";
import { YesOrNo } from "@/components/did-you-talk";
import { useMe, useWords } from "@/components/screens";
import { ApiError } from "@/lib/api";
import { askForMicrophone, type Brought, notNow, pressJoin } from "@/lib/brought";
import { isMicrophoneDenied } from "@/lib/call";
import { callPage } from "@/lib/phones";
import { primary, secondary, title } from "@/lib/ui";

type Props = {
  id: string;
  name: string;
  personId: number;
  brought: Brought;
  /** To ask the server again at once. */
  onChange: () => void;
};

/**
 * The AI rang them at a set time, to ask whether they are free for the user. One press, and the user's
 * phone rings once they have finished speaking. To talk in the app it leads to the page of the call,
 * which has no menu that would end it.
 */
export function BroughtCall({ id, name, personId, brought, onChange }: Props) {
  const words = useWords();
  const me = useMe();
  const { bringIn: t, live, phones, ring } = words;
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const { state, comes } = brought;
  const page = `/join#${encodeURIComponent(id)}`;

  async function doing(work: () => Promise<unknown>) {
    setBusy(true);
    setProblem(null);
    try {
      await work();
    } catch (error) {
      if (isMicrophoneDenied(error)) setProblem(ring.allowMicrophone);
      // Too late: the page says how it stands now, and that is all there is to say.
      else if (!(error instanceof ApiError && error.status === 409)) setProblem(ring.didntGoThrough);
    } finally {
      setBusy(false);
      onChange();
    }
  }

  const join = () =>
    doing(async () => {
      if (comes === "page") await askForMicrophone();
      const { token } = await pressJoin(id);
      if (token) window.location.replace(page); // a plain load, because it reads the ID from the address
    });

  const [what, more] = ((): [string, string?] => {
    switch (state) {
      case "ringing":
        return [ring.phoneRinging];
      case "asking":
        return [live.title(name), phones.asking];
      case "free":
        return [t.isFree(name)];
      case "pressed":
        return [phones.connecting, comes === "phone" ? t.pressedPhone : t.pressedPage];
      case "connecting":
        return [phones.connecting, comes === "phone" ? live.joining : undefined];
      case "did_you_talk":
        return [words.today.didYouTalk(name)];
      case "talking":
        return [ring.talking(name)];
      case "over":
        return brought.was_free ? [t.wasFree(name), t.overText] : [live.over];
    }
  })();

  return (
    <div className={middle}>
      <Columns>
        <Column>
          <div className={`flex flex-col gap-4 ${sheet}`} aria-live="polite">
            <h1 className={title}>{what}</h1>
            {more && <p className="text-2xl">{more}</p>}
          </div>
        </Column>
        <Column>
          {problem && (
            <p role="alert" className="text-xl text-danger">
              {problem}
            </p>
          )}
          {state === "free" && (
            <button type="button" onClick={join} disabled={busy} className={primary}>
              {busy ? words.oneMoment : t.join}
            </button>
          )}
          {comes === "page" && ["pressed", "connecting", "talking"].includes(state) && (
            <a href={page} className={primary}>
              {phones.goBack}
            </a>
          )}
          {state === "pressed" && (
            <button type="button" onClick={() => void doing(() => notNow(id))} disabled={busy} className={secondary}>
              {ring.notNowButton}
            </button>
          )}
          {state === "did_you_talk" && <YesOrNo id={id} main onSaid={onChange} />}
          {state === "over" && brought.was_free && (
            <Link href={callPage({ ...WHO, id: personId }, me)} className={primary}>
              {ring.callNow}
            </Link>
          )}
          {state === "over" && (
            <Link href={`/people/${personId}`} className={secondary}>
              {name}
            </Link>
          )}
        </Column>
      </Columns>
    </div>
  );
}

/** Only real grown-ups without an account in the app are rung at a set time. */
const WHO = { is_practice: false, is_sample: false, is_adult: true, connection: "none", has_app: false } as const;
