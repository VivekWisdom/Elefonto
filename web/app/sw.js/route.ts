import app from "../../../app.config.json";
import { saysOf, worker } from "@/lib/notifications";
import { ALL_LANGUAGES, htmlLang } from "@/lib/languages";
import { loadWords, wordsIn } from "@/lib/words";
import { en } from "@/lib/words/en";

/**
 * The script that shows our notifications, also while no page is open. It holds their texts in every
 * language, because it can't rely on fetching any. It keeps no pages and answers no requests.
 */
async function script() {
  await Promise.all(ALL_LANGUAGES.map(loadWords));
  const texts = Object.fromEntries(
    ALL_LANGUAGES.map((language) => {
      const words = wordsIn(language) ?? en;
      return [language, { lang: htmlLang(language), someone: words.notify.someone, says: saysOf(words) }];
    }),
  );
  return `const APP = ${JSON.stringify(app.name)};
const TEXTS = ${JSON.stringify(texts)};
(${worker})();
`;
}

export async function GET() {
  return new Response(await script(), {
    headers: { "Content-Type": "text/javascript; charset=utf-8", "Cache-Control": "no-cache" },
  });
}
