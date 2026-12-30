import { Wordmark } from "./logo/wordmark";

/**
 * For the `main` of a page without the menu: calls, and what a link opens. On a computer it is one
 * white sheet in the middle of the window, with what is going on at the left and what to press at the
 * right (`Side`). With nothing to press it is a narrower sheet. On a phone none of this is there.
 * It has no `data-wide`: that is only for the pages beside the menu and the setup.
 */
export const alone =
  "mx-auto flex w-full max-w-md flex-1 flex-col lg:my-auto lg:w-[calc(100%-4rem)] lg:max-w-3xl lg:flex-none lg:rounded-3xl lg:bg-white lg:p-14 lg:text-left lg:shadow-sm lg:shadow-foreground/10 lg:[&_[data-foot]]:bg-white lg:has-[>[data-side]:not(:empty)]:grid lg:has-[>[data-side]:not(:empty)]:max-w-5xl lg:has-[>[data-side]:not(:empty)]:items-center lg:grid-cols-2 lg:items-stretch lg:gap-x-16";

/** What to press on such a page, or to fill in. On a phone it stands below the rest, as if this box
 * weren't there. */
export function Side({ children }: { children: React.ReactNode }) {
  return (
    <div data-side className="contents lg:flex lg:min-w-0 lg:flex-col lg:gap-6">
      {children}
    </div>
  );
}

/**
 * Whose page this is, at the top of it. With the elephant of `LogoMark` below (`mark`), the name stands
 * without a second one, because he is the AI, and a phone shows only him. It leads nowhere, or a press
 * would leave a call. Never where someone may need help.
 */
export function Named({ mark = false }: { mark?: boolean }) {
  return (
    <Wordmark
      icon={!mark}
      className={`h-12 self-start lg:col-span-2 lg:justify-self-start ${mark ? "hidden lg:block" : ""}`}
    />
  );
}
