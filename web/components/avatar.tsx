const COLOURS = ["bg-[#f4b23c]/45", "bg-accent/20", "bg-[#b8321f]/20", "bg-foreground/15"];

/** The first letter of their name. The app keeps no photos of anyone. */
const SIZES = {
  usual: "size-13 text-2xl",
  small: "size-9 text-lg", // in the menu on a computer
  inCall: "size-11 text-xl short:size-9 short:text-lg", // twelve of them have to fit on a phone
};

export function Avatar({ id, name, small, inCall }: { id: number; name: string; small?: boolean; inCall?: boolean }) {
  // Whole letters, with the vowel signs that Indian scripts put around them.
  const [first] = new Intl.Segmenter(undefined, { granularity: "grapheme" }).segment(name);
  return (
    <span
      aria-hidden
      className={`flex shrink-0 items-center justify-center rounded-full font-semibold ${SIZES[small ? "small" : inCall ? "inCall" : "usual"]} ${COLOURS[id % COLOURS.length]}`}
    >
      {first?.segment.toUpperCase()}
    </span>
  );
}
