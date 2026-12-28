type Props = { className?: string; children: React.ReactNode };

/**
 * Two columns on a wide screen, wider than the page around them. On a phone, and on the tour, none
 * of these boxes is there: what they hold stands one below the other, in the order it is written.
 * What `wide:` means is in globals.css.
 */
export function Columns({ className = "", children }: Props) {
  return (
    <div
      className={`contents wide:mx-[calc(50%-var(--wide)/2)] wide:grid wide:grid-cols-[repeat(2,minmax(0,1fr))] wide:items-start wide:gap-x-16 ${className}`}
    >
      {children}
    </div>
  );
}

export function Column({ className = "", children }: Props) {
  return (
    <div className={`contents wide:flex wide:flex-col wide:gap-8 ${className}`}>{children}</div>
  );
}
