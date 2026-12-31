/** The other one speaks, and only the translation will be heard. So that nobody takes the silence for a
 * line that broke off. Without words: it stands beside the name, in every language. Its place stays free. */
export function TheirVoice({ speaks }: { speaks: boolean }) {
  return (
    <span aria-hidden data-speaks={speaks || undefined} className="flex h-8 items-center gap-1.5">
      {speaks &&
        [0, 150, 300, 150].map((wait, at) => (
          <span
            key={at}
            style={{ animationDelay: `-${wait}ms` }}
            className="h-6 w-1.5 animate-[speaks_450ms_ease-in-out_infinite_alternate] rounded-full bg-accent motion-reduce:animate-none"
          />
        ))}
    </span>
  );
}
