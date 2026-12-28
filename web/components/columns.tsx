type Props = { className?: string; children: React.ReactNode };

/**
 * On a wide screen the main thing of a page, and beside it a narrower column for the rest. Wider
 * than the page around them. On a phone none of these boxes is there: what they hold
 * stands one below the other, in the order it is written. What `wide:` means is in globals.css.
 */
export function Columns({ className = "", children }: Props) {
  return (
    <div
      className={`contents wide:mx-[calc(50%-var(--wide)/2)] wide:grid wide:grid-cols-[minmax(0,1fr)_clamp(17rem,28vw,23rem)] wide:items-start wide:gap-x-10 ${className}`}
    >
      {children}
    </div>
  );
}

export function Column({ className = "", children }: Props) {
  return (
    <div className={`contents wide:flex wide:min-w-0 wide:flex-col wide:gap-6 ${className}`}>
      {children}
    </div>
  );
}

/** A white sheet under things that belong together, on a wide screen only. A button to save stays
 * short there, or the elephant's would cover its end. */
export const sheet =
  "wide:rounded-3xl wide:bg-white wide:p-6 wide:shadow-sm wide:shadow-foreground/10 wide:[&_[data-foot]]:bg-white wide:[&_button[type=submit]]:max-w-80";
/** The page's heading, above both columns. */
export const above = "wide:col-span-full";
/** A form over the whole width, with its short fields in pairs. What has `above` takes a whole line. */
export const wideForm = `wide:mx-[calc(50%-var(--wide)/2)] wide:grid wide:grid-cols-2 wide:items-start wide:gap-x-8 ${sheet}`;
/** The same for a box that has a border on a phone. */
export const boxed = `${sheet} wide:border-transparent`;
/** The same around lines that open. The line above the first one is cut off. */
export const folds = `${sheet} wide:overflow-hidden wide:py-0 wide:*:first:-mt-px`;
