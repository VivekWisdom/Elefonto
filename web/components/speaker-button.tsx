"use client";

import { useWords } from "@/components/screens";
import { setLoud, useCallSound } from "@/lib/call-sound";
import { secondary } from "@/lib/ui";

/** Louder, or back to the ear. Only in the phone app, during a call and without headphones. */
export function SpeakerButton() {
  const { phones } = useWords();
  const { choice, loud } = useCallSound();
  if (!choice) return null;
  return (
    <button type="button" aria-pressed={loud} className={secondary} onClick={() => void setLoud(!loud)}>
      {loud ? phones.speakerOff : phones.speakerOn}
    </button>
  );
}
