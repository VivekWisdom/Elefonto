"use client";

import { useEffect } from "react";
import { htmlLang } from "@/lib/languages";
import { keepHelp, useHelp } from "@/lib/late";
import { closeOver, ON_TOP } from "@/lib/over-page";
import { danger, quiet, secondary } from "@/lib/ui";
import { wordsIn } from "@/lib/words";
import { en } from "@/lib/words/en";
import { useChosenLanguage } from "./screens";

/**
 * 112, when an answer to the elephant was checked only after they had gone on to something else. It
 * stands above every page, stays there while they scroll or open another, and goes only by a press.
 */
export function LateHelp() {
  const help = useHelp();
  const language = useChosenLanguage(); // outside `Screens`, whose words would be English here
  const words = wordsIn(language);
  const t = (words ?? en).tell;
  useEffect(() => {
    if (help) closeOver();
  }, [help]);
  return (
    <div
      role="alert"
      data-urgent={help ? "" : undefined}
      {...(help && ON_TOP)}
      lang={words ? htmlLang(language) : "en"}
      className="sticky top-0 z-40 border-b-4 border-danger bg-white shadow-lg empty:hidden"
    >
      {help && (
        <div className="mx-auto flex w-full max-w-md flex-col gap-2 px-6 py-3">
          {help === "danger" && <p className="text-xl font-semibold text-danger">{t.danger}</p>}
          <a
            href="tel:112"
            className={help === "danger" ? danger : `${secondary} text-balance text-danger`}
          >
            {help === "danger" ? (words ?? en).help.call112 : t.inDanger}
          </a>
          <button type="button" onClick={() => keepHelp(null)} className={quiet}>
            {t.close}
          </button>
        </div>
      )}
    </div>
  );
}
