"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { primary, secondary } from "@/lib/ui";
import { boxed } from "./columns";
import { useWords } from "./screens";

/** A call that was put through to the user's own phone. Nobody but the two can know how it went. */
export type NotKnown = { id: string; name: string };

/** The two answers. `main`: the page is about nothing else. */
export function YesOrNo({ id, main, onSaid }: { id: string; main?: boolean; onSaid: (talked: boolean) => void }) {
  const words = useWords();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function say(talked: boolean) {
    setBusy(true);
    setFailed(false);
    try {
      await api(`/api/together/${encodeURIComponent(id)}/did-you-talk`, { method: "POST", json: { talked } });
      onSaid(talked);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {failed && (
        <p role="alert" className="text-xl text-danger">
          {words.didntSave}
        </p>
      )}
      <button type="button" disabled={busy} className={main ? primary : secondary} onClick={() => void say(true)}>
        {words.today.weTalked}
      </button>
      <button type="button" disabled={busy} className={secondary} onClick={() => void say(false)}>
        {words.today.didntTalk}
      </button>
    </>
  );
}

/** On Today, once for each such call. */
export function DidYouTalk({ calls, onSaid }: { calls: NotKnown[]; onSaid: () => void }) {
  const { today } = useWords();
  return calls.map(({ id, name }) => (
    <section key={id} className={`flex flex-col gap-3 rounded-2xl border-2 border-accent px-5 py-4 ${boxed}`}>
      <h2 className="text-xl font-semibold wrap-anywhere">{today.didYouTalk(name)}</h2>
      <YesOrNo id={id} onSaid={onSaid} />
    </section>
  ));
}
