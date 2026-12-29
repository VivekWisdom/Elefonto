"use client";

import { useState } from "react";
import { Wordmark } from "@/components/logo/wordmark";
import { useWords } from "@/components/screens";
import { primary, title } from "@/lib/ui";
import type { StepProps } from "./setup-screen";

export function How({ next }: StepProps) {
  const words = useWords();
  const t = words.how;
  const [at, setAt] = useState(0);
  const parts = [
    { title: t.link, text: t.linkText },
    { title: t.talk, text: t.talkText },
    { title: t.ai, text: t.aiText },
  ];
  const part = parts[at];
  return (
    <>
      <div className="flex flex-1 flex-col justify-center gap-4" aria-live="polite">
        {at === 0 && <Wordmark className="mb-2 h-12 self-center wide:hidden" />}
        <h1 className={title}>{part.title}</h1>
        <p className="text-2xl">{part.text}</p>
      </div>
      {/* Not kept in view: that an AI speaks first has to pass by before it. */}
      <button
        type="button"
        className={primary}
        onClick={() => (at + 1 < parts.length ? setAt(at + 1) : next())}
      >
        {words.next}
      </button>
    </>
  );
}
