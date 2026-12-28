type Props = { className?: string; children: React.ReactNode };

/**
 * On a wide screen the main thing of a page, and beside it a narrower column for the rest. Wider
 * than the page around them. On a phone, and on the tour, none of these boxes is there: what they
 * hold stands one below the other, in the order it is written. What `wide:` means is in globals.css.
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

/** A white sheet under things that belong together, on a wide screen only. */
export const sheet = "wide:rounded-3xl wide:bg-white wide:p-6 wide:shadow-sm wide:shadow-foreground/10";
/** The same for a box that has a border on a phone. */
export const boxed = `${sheet} wide:border-transparent`;
/** The same around lines that open. The line above the first one is cut off. */
export const folds = `${sheet} wide:overflow-hidden wide:py-0 wide:*:first:-mt-px`;
