const COLOURS = ["bg-[#f4b23c]/45", "bg-accent/20", "bg-[#b8321f]/20", "bg-foreground/15"];

/** The first letter of their name. The app keeps no photos of anyone. */
export function Avatar({ id, name, small }: { id: number; name: string; small?: boolean }) {
  // Whole letters, with the vowel signs that Indian scripts put around them.
  const [first] = new Intl.Segmenter(undefined, { granularity: "grapheme" }).segment(name);
  return (
    <span
      aria-hidden
      className={`flex shrink-0 items-center justify-center rounded-full font-semibold ${small ? "size-9 text-lg" : "size-13 text-2xl"} ${COLOURS[id % COLOURS.length]}`}
    >
      {first?.segment.toUpperCase()}
    </span>
  );
}
