import { htmlLang, type Language } from "@/lib/languages";

/** A line as it was said, with the same in the other language below it, if that is another. */
export function Both({
  first,
  second,
  size = "text-2xl md:text-3xl",
}: {
  first: [lang: Language, text: string];
  second: [lang: Language, text: string];
  size?: string;
}) {
  return (
    <>
      <span lang={htmlLang(first[0])} className={`block leading-tight font-semibold text-balance ${size}`}>
        {first[1]}
      </span>
      {second[0] !== first[0] && (
        <span lang={htmlLang(second[0])} className="mt-0.5 block text-lg leading-snug text-balance opacity-85">
          {second[1]}
        </span>
      )}
    </>
  );
}
