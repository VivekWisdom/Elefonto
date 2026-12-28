"use client";

import { useEffect, useRef } from "react";
import { useLoad } from "@/lib/api";
import { langOf } from "@/lib/languages";
import { dayAndMonth } from "@/lib/times";
import { heading, hint } from "@/lib/ui";
import type { Answer } from "./chat";
import { useWords } from "./screens";

const AGAIN_MS = 5_000;

type Props = {
  person: string;
  /** Changes when it has to be looked at again. */
  turn: number;
};

/**
 * They may need help. It stands above the whole page and asks for itself, so nothing else there can
 * hold it up, or hide it by failing. Never folded, and never scrolled away with the chat.
 */
export function NeedsHelp({ person, turn }: Props) {
  const words = useWords();
  const path = `/api/people/${encodeURIComponent(person)}/chat/help`;
  const { data: answer, failed, reload } = useLoad<Answer | null>(path);
  const read = useRef(turn);
  useEffect(() => {
    if (read.current === turn) return;
    read.current = turn;
    reload();
  }, [turn, reload]);

  // Nobody would know that it is missing, so it is asked for again until there is an answer.
  const again = failed === true || (failed !== null && failed.status >= 500);
  useEffect(() => {
    if (!again) return;
    const timer = setInterval(reload, AGAIN_MS);
    return () => clearInterval(timer);
  }, [again, reload]);

  if (!answer) return null;
  const said = answer.shown ?? answer.text;
  return (
    <section data-urgent className="flex flex-col gap-2 rounded-2xl border-2 border-danger px-5 py-4">
      <h2 className={`${heading} text-danger`}>{words.family.sayUrgent}</h2>
      {/* Empty if it couldn't be unlocked. That they may need help is shown all the same. */}
      {said && (
        <p lang={langOf(said)} className="text-xl whitespace-pre-wrap wrap-anywhere">
          {said}
        </p>
      )}
      <p className={hint}>{dayAndMonth(new Date(answer.at), words)}</p>
    </section>
  );
}
