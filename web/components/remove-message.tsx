"use client";

import { useState } from "react";
import { danger, secondary } from "@/lib/ui";
import { useWords } from "./screens";

type Props = {
  /** An answer to it was a call for help, and would go with it. */
  urgent: boolean;
  busy: boolean;
  onRemove: () => void;
};

/** Deletes one message with its answer. */
export function RemoveMessage({ urgent, busy, onRemove }: Props) {
  const words = useWords();
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <button
        type="button"
        disabled={busy}
        className={secondary}
        onClick={() => (urgent ? setAsking(true) : onRemove())}
      >
        {words.family.sayRemove}
      </button>
    );
  }
  return (
    <div className="flex w-full flex-col gap-3">
      <p role="status" className="text-xl font-semibold">
        {words.chat.removeHelp}
      </p>
      {/* The safe one comes first, so that a double tap can't delete anything. */}
      <button type="button" disabled={busy} className={secondary} onClick={() => setAsking(false)}>
        {words.keepIt}
      </button>
      <button type="button" disabled={busy} className={danger} onClick={onRemove}>
        {words.family.sayRemove}
      </button>
    </div>
  );
}
