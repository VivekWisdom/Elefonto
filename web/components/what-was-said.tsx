"use client";

import { useState } from "react";
import { useLoad } from "@/lib/api";
import type { CallLanguage } from "@/lib/call-languages";
import { htmlLang } from "@/lib/languages";
import app from "../../app.config.json";
import { Fold } from "./fold";
import { LoadFailed } from "./load-failed";
import { Loading } from "./loading";
import { useWords } from "./screens";

export type Chat = { language: CallLanguage; lines: { by_person: boolean; text: string }[] };

/** What was said in one chat. Asked for only once somebody opens it. */
export function WhatWasSaid({ callId, person }: { callId: string; person: string }) {
  const t = useWords().kept;
  const [opened, setOpened] = useState(false);
  return (
    <Fold title={t.said} onOpen={() => setOpened(true)}>
      {opened && <Load callId={callId} person={person} />}
    </Fold>
  );
}

function Load({ callId, person }: { callId: string; person: string }) {
  const { data, failed, reload } = useLoad<Chat>(`/api/words/calls/${callId}`);
  if (!data) return failed ? <LoadFailed error={failed} onRetry={reload} /> : <Loading />;
  return <Lines chat={data} person={person} />;
}

/** Back and forth, as they said it. A name stands only where the other one begins to speak. */
export function Lines({ chat, person }: { chat: Chat; person: string }) {
  return (
    <ul lang={htmlLang(chat.language)} className="flex flex-col gap-2 text-xl">
      {chat.lines.map(({ by_person, text }, at) => {
        const turn = at === 0 || chat.lines[at - 1].by_person !== by_person;
        return (
          <li key={at} className={by_person ? "" : "text-muted"}>
            {turn && (
              <span className="block pt-2 text-lg font-semibold">
                {by_person ? person : app.name}
              </span>
            )}
            {text}
          </li>
        );
      })}
    </ul>
  );
}
