"use client";

import { useLoad } from "@/lib/api";
import type { Me } from "@/lib/people";

/**
 * What changes once the elephant on Today answers aloud. It stands on the page only for someone he
 * answers. Check the code before changing a line, as for the rest of the page.
 */
export function SpokenAnswers() {
  const { data: me } = useLoad<Me>("/api/me");
  if (!me?.tell_speaks) return null;
  return (
    <div>
      <dt className="font-semibold">When the elephant answers aloud</dt>
      <dd className="text-muted">
        Sarvam speaks his answers, so it gets the line with the name, day and time in it. The sound of a
        line with a name is never saved here. If you ask for a reminder and all of it is clear, or say
        “Not today”, it’s saved at once, and you can undo it. After he asks “Call Mammi now?” aloud,
        your microphone is on for up to five seconds. If you speak, that recording goes to Sarvam, which
        writes it down and checks the words for danger. We keep neither. If you switch his voice off in
        Settings, only your browser keeps a note of that.
      </dd>
    </div>
  );
}
