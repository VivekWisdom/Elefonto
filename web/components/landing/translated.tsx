import type { Language } from "@/lib/languages";
import { en } from "@/lib/words/en";
import { LogoMark } from "@/components/logo/logo-mark";
import { Both } from "./both";
import { EXAMPLES } from "./examples";

/** A made-up call with the AI translating: Mammi in her language, and the user in English. */
export function Translated({ theirs }: { theirs: Language }) {
  const [hers, yours] = [EXAMPLES[theirs], EXAMPLES.en];
  return (
    <section className="flex flex-col rounded-[2rem] bg-[#f2b134] px-5 py-8 md:p-10">
      <h3 className="text-center text-3xl leading-tight font-semibold tracking-tight text-balance md:text-4xl">
        <span className="block">Mammi speaks {en.callLanguages[theirs]}.</span> You speak English.
      </h3>
      <p className="mt-2 text-center text-lg">An example. The AI stays and translates.</p>
      <ol className="mt-6 flex flex-1 flex-col justify-center gap-3 md:gap-4">
        <li className="pop flex items-start gap-3 rounded-3xl bg-foreground p-4 text-background md:p-5">
          <LogoMark moves={false} className="size-12" />
          <p>
            <span className="sr-only">AI: </span>
            <Both
              first={[theirs, hers.translator.join(" ")]}
              second={["en", yours.translator.join(" ")]}
              size="text-xl"
            />
          </p>
        </li>
        {hers.chat.map((line, at) => {
          const isHers = at % 2 === 0;
          const [hersIs, yoursIs]: [Language, string][] = [
            [theirs, line],
            ["en", yours.chat[at]],
          ];
          return (
            <li
              key={line}
              style={{ animationDelay: `${(at + 1) * 0.35}s` }}
              className={`pop max-w-[88%] rounded-3xl px-5 py-3 ${isHers ? "origin-bottom-left self-start rounded-bl-none bg-white" : "origin-bottom-right self-end rounded-br-none bg-accent text-white"}`}
            >
              <b className="text-base font-semibold opacity-80">{isHers ? "Mammi" : "You"}</b>
              <Both first={isHers ? hersIs : yoursIs} second={isHers ? yoursIs : hersIs} size="text-xl md:text-2xl" />
            </li>
          );
        })}
      </ol>
      <p className="mt-6 text-center text-lg font-semibold text-balance">
        Off until you switch it on for someone. For adults only.
      </p>
    </section>
  );
}
