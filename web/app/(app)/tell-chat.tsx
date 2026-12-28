"use client";

import { Fold } from "@/components/fold";
import { useWords } from "@/components/screens";
import { langOf } from "@/lib/languages";
import type { Told } from "@/lib/tell";
import app from "../../../app.config.json" with { type: "json" };

/** What the user said, as tidied, and what he answered. */
export type Exchange = { told: Told; answer: string };

const LAST = 4;

/** With one more at the end. The same sentence again, once they said who is meant, takes its place. */
export const withOne = (chat: Exchange[], one: Exchange) =>
  [...chat.filter(({ told }) => told !== one.told), one].slice(-LAST);

type Props = {
  chat: Exchange[];
  /** What the open card is about: the card is his answer, so only their words stand above it. */
  now?: Told;
  /** A card or its result is open. */
  open: boolean;
  /** The card shows their words itself. */
  shown: boolean;
};

/** The last exchange, and one line that opens the ones before. Kept only by the page that is open. */
export function Chat({ chat, now, open, shown }: Props) {
  const words = useWords();
  const last = open ? undefined : chat[chat.length - 1];
  const before = chat.filter(({ told }) => (open ? told !== now : told !== last?.told));
  return (
    <>
      {before.length > 0 && (
        <Fold title={words.tell.before}>
          {before.map((one, at) => (
            <Both key={at} {...one} />
          ))}
        </Fold>
      )}
      {last && <Both {...last} />}
      {open && now && !shown && <Bubble mine>{now.text}</Bubble>}
    </>
  );
}

function Both({ told, answer }: Exchange) {
  return (
    <div className="flex flex-col gap-2">
      <Bubble mine>{told.text}</Bubble>
      <Bubble>{answer}</Bubble>
    </div>
  );
}

/** Quieter than in the chat with a person: the card and its button come first. */
function Bubble({ mine, children }: { mine?: boolean; children: string }) {
  const words = useWords();
  const side = mine
    ? "self-end rounded-br-md bg-foreground/10"
    : "self-start rounded-bl-md bg-white shadow-sm";
  return (
    <p
      lang={mine ? langOf(children) : undefined}
      className={`${side} max-w-[88%] rounded-3xl px-4 py-2 text-lg wrap-anywhere`}
    >
      <span className="sr-only">{mine ? words.thread.you : app.name}: </span>
      {children}
    </p>
  );
}
