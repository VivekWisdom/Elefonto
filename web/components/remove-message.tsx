"use client";

import { useState } from "react";
import { danger, quiet, secondary } from "@/lib/ui";
import { useWords } from "./screens";

type Props = {
  /** The button that deletes, and the one that says yes to the warning. */
  ask: string;
  /** What has to be read first. Without it one press is enough. */
  warning?: string | false;
  busy: boolean;
  /** No real button to begin with. */
  small?: boolean;
  onRemove: () => void;
};

/** Deletes one message, one answer or the whole chat. */
export function RemoveMessage({ ask, warning, busy, small, onRemove }: Props) {
  const words = useWords();
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <button
        type="button"
        disabled={busy}
        className={small ? quiet : secondary}
        onClick={() => (warning ? setAsking(true) : onRemove())}
      >
        {ask}
      </button>
    );
  }
  return (
    <div className="flex w-full flex-col gap-3">
      <p role="status" className="text-xl font-semibold">
        {warning}
      </p>
      {/* The safe one comes first, so that a double tap can't delete anything. */}
      <button type="button" disabled={busy} className={secondary} onClick={() => setAsking(false)}>
        {words.keepIt}
      </button>
      <button
        type="button"
        disabled={busy}
        className={danger}
        onClick={() => {
          setAsking(false);
          onRemove();
        }}
      >
        {ask}
      </button>
    </div>
  );
}
