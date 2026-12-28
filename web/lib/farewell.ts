/**
 * What the front page says once after someone deleted everything. The sentence itself is kept, in the
 * language they had: deleting also sets the screens back to English. It says nothing about anyone.
 */
const KEY = "farewell";

/** Undefined until this page has looked. After that it stays the same for as long as the page is open. */
let said: string | null | undefined;

export function sayGoodbye(sentence: string) {
  try {
    sessionStorage.setItem(KEY, sentence);
  } catch {
    // The browser keeps nothing for this site. Everything is deleted all the same.
  }
}

/** Taken out as it is read, so loading the page again doesn't say it a second time. */
export function goodbye(): string | null {
  if (said === undefined) {
    try {
      said = sessionStorage.getItem(KEY);
      sessionStorage.removeItem(KEY);
    } catch {
      said = null;
    }
  }
  return said;
}
