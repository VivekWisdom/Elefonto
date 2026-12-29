"use client";

import { htmlLang, LANGUAGES } from "@/lib/languages";
import { AndroidLink } from "../android-link";
import { useChosenLanguage, useWords } from "../screens";
import { switchTo, usePage } from "./in-language";
import { Languages } from "./languages";

const item =
  "flex min-h-12 items-center gap-1.5 rounded-full border-2 border-foreground/20 px-2 text-base font-semibold md:px-4 md:text-xl";

/**
 * The right side of the top of the page. The page changes to the language chosen here, and the app
 * opens in it. Someone who has a space (`inside`) has theirs in Settings.
 */
export function Menu({ inside }: { inside?: boolean }) {
  const { t } = usePage();
  const { share } = useWords();
  const chosen = useChosenLanguage();

  return (
    <nav aria-label={t.menu.label} className="flex max-w-full shrink-0 items-center gap-1.5 max-[26rem]:gap-1 md:gap-3">
      <AndroidLink
        name={share.get}
        short="max-lg:sr-only"
        className={`${item} justify-center max-lg:min-w-12 focus-visible:outline-4 focus-visible:outline-foreground`}
      />
      <a
        href="/guide"
        className={`${item} justify-center max-md:min-w-12 focus-visible:outline-4 focus-visible:outline-foreground`}
      >
        <svg viewBox="0 0 24 24" aria-hidden className="size-6 fill-none stroke-current stroke-2 md:hidden">
          <path strokeLinejoin="round" d="M12 6c-2-1.6-5-2-9-2v14c4 0 7 .4 9 2 2-1.6 5-2 9-2V4c-4 0-7 .4-9 2Zm0 0v14" />
        </svg>
        <span className="max-md:sr-only">{t.menu.guide}</span>
      </a>
      {!inside && (
        <Languages label={t.menu.language} value={chosen} onChoose={switchTo} className={`${item} max-[26rem]:[&>svg]:hidden`}>
          <span aria-hidden lang={htmlLang(chosen)}>
            {LANGUAGES[chosen].own}
          </span>
        </Languages>
      )}
    </nav>
  );
}
