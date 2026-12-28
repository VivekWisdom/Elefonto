import { Avatar } from "@/components/avatar";
import type { Place, Someone } from "@/lib/family/room";
import type { FamilyWords } from "@/lib/family/words";

/** Always the same colour for the same person, on everybody's screen. */
export const colourOf = (identity: string) =>
  [...identity].reduce((sum, letter) => (sum * 31 + letter.charCodeAt(0)) % 997, 7);

/** Everyone in a place that stays theirs. Nothing here can be pressed: the list is under "More". */
export function WhoIsHere({
  words: t,
  me,
  places,
  aloud,
}: {
  words: FamilyWords;
  me: Someone;
  places: Place[];
  /** Whose words the AI says right now. To the reader it is they who speak. */
  aloud: string | null;
}) {
  const all: Place[] = [{ ...me, here: true }, ...places].map((one) => ({
    ...one,
    speaking: one.speaking || (one.here && one.identity === aloud),
  }));
  return (
    <ul
      aria-label={t.who}
      className="grid grid-cols-[repeat(auto-fill,minmax(4.6rem,1fr))] content-start gap-x-1 gap-y-1.5 pt-1.5 short:gap-y-1 tight:hidden md:grid-cols-[repeat(auto-fill,minmax(6rem,1fr))] md:gap-y-4"
    >
      {all.map((one, at) => (
        <li
          key={at === 0 ? "me" : `${at}`}
          className={`flex min-w-0 flex-col items-center ${one.here ? "" : "opacity-45"}`}
        >
          <span
            className={`relative rounded-full transition-shadow motion-reduce:transition-none ${one.speaking ? "ring-3 ring-accent ring-offset-2 ring-offset-background" : ""}`}
          >
            <Avatar inCall id={colourOf(one.identity)} name={one.name} />
            {one.here && one.muted && (
              <span className="absolute -right-2.5 -bottom-1.5 flex size-6 short:size-5 items-center justify-center rounded-full bg-background">
                <MicOff className="size-5 text-muted short:size-4" />
              </span>
            )}
          </span>
          <span
            className={`mt-1.5 w-full truncate text-center text-base leading-tight ${one.speaking ? "font-semibold text-accent" : ""}`}
          >
            {at === 0 ? t.you : one.name}
          </span>
          <span className="sr-only">
            {!one.here ? t.gone : one.speaking ? t.speaking : one.muted ? t.micOff : ""}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function MicOff({ className }: { className: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={`fill-none stroke-current stroke-2 ${className}`} strokeLinecap="round">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3M3 3l18 18" />
    </svg>
  );
}

export function MicOn({ className }: { className: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={`fill-none stroke-current stroke-2 ${className}`} strokeLinecap="round">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
    </svg>
  );
}
