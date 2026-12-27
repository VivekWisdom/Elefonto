import type { Picked } from "./phone-app.ts";

/**
 * Reads a contact file (vCard 2.1, 3.0 and 4.0) in the browser, for phones without a picker. Only
 * names and one number each are taken, and the file never leaves this page. A broken file gives
 * nothing, never an error.
 */

export const LARGEST_FILE = 5 * 1024 * 1024; // bytes
export const MOST_PEOPLE = 5000;

export async function readContactFile(file: Blob): Promise<Picked[]> {
  if (file.size > LARGEST_FILE) return [];
  try {
    return peopleIn(new Uint8Array(await file.arrayBuffer()));
  } catch {
    return [];
  }
}

export function peopleIn(file: Uint8Array): Picked[] {
  const people: Picked[] = [];
  let card: string[] | null = null;
  // One character for each byte: a line may be cut in the middle of a letter, and each value can
  // have a character set of its own. So letters are made only once a value is whole.
  for (const line of bytesAsText(file).split(/\r\n?|\n/)) {
    if (/^BEGIN:VCARD\s*$/i.test(line)) card = [];
    else if (card && /^END:VCARD\s*$/i.test(line)) {
      const person = personIn(card);
      card = null;
      if (person && people.push(person) === MOST_PEOPLE) break;
    } else card?.push(line);
  }
  return people;
}

type Field = { name: string; parts: string[]; settings: string };

function personIn(card: string[]): Picked | null {
  let full = "";
  let inParts = "";
  let phone = "";
  let mobile = "";
  for (const { name, parts, settings } of fieldsIn(card)) {
    if (name === "FN") full ||= oneLine(parts[0]);
    if (name === "N") {
      const [family = "", given = "", more = ""] = parts;
      inParts ||= oneLine(`${given} ${more} ${family}`);
    }
    if (name === "TEL") {
      const number = oneLine(parts[0].replace(/^tel:/i, ""));
      phone ||= number;
      if (/\b(CELL|IPHONE|MOBILE)\b/i.test(settings)) mobile ||= number;
    }
    // A list of people, not a person.
    if (name.endsWith("KIND") && /^group$/i.test(parts[0])) return null;
  }
  const name = full || inParts;
  return name ? { name, phone: mobile || phone } : null;
}

const oneLine = (text: string) => text.replace(/\s+/g, " ").trim();

const WANTED = /^(?:[\w-]+\.)?(FN|N|TEL|KIND|X-ADDRESSBOOKSERVER-KIND)((?:;(?:"[^"]*"|[^":])*)?):(.*)$/i;

function* fieldsIn(card: string[]): Generator<Field> {
  // A long line goes on in the next one, which starts with a space. The oldest version keeps it.
  const old = card.some((line) => /^VERSION:2\.1\s*$/i.test(line));
  const lines = card.join("\n").replace(/\n([ \t])/g, old ? "$1" : "").split("\n");
  for (let at = 0; at < lines.length; at += 1) {
    const found = WANTED.exec(lines[at]);
    if (!found) continue;
    const [, name, settings] = found;
    const pieces = [found[3]];
    const quoted = /QUOTED-PRINTABLE/i.test(settings);
    // Here a long line ends with "=".
    while (quoted && pieces.at(-1)?.endsWith("=") && at + 1 < lines.length) {
      pieces.push(pieces.pop()!.slice(0, -1), lines[(at += 1)]);
    }
    const charset = /CHARSET="?([\w.:-]+)/i.exec(settings)?.[1];
    const value = pieces.join("");
    // A full name is one text. Of the others no more than three parts are used, and a broken file
    // can have millions.
    const used = name.toUpperCase() === "FN" ? [value] : partsOf(value).slice(0, 3);
    const parts = used.map((part) =>
      unescaped(lettersOf(quoted ? unquoted(part) : part, charset)),
    );
    yield { name: name.toUpperCase(), parts, settings };
  }
}

/** Between the ";" signs. What follows a "\\" belongs to the text, also another "\\". */
function partsOf(value: string) {
  const parts = [];
  let from = 0;
  for (let at = 0; at < value.length; at += 1) {
    if (value[at] === "\\") at += 1;
    else if (value[at] === ";") {
      parts.push(value.slice(from, at));
      from = at + 1;
    }
  }
  return [...parts, value.slice(from)];
}

const unquoted = (text: string) =>
  text.replace(/=([0-9A-F]{2})/gi, (_, byte: string) => String.fromCharCode(parseInt(byte, 16)));

const unescaped = (text: string) =>
  text.replace(/\\([nN\\,;:])/g, (_, letter: string) => (letter.toLowerCase() === "n" ? " " : letter));

function lettersOf(text: string, charset = "utf-8") {
  const bytes = Uint8Array.from(text, (letter) => letter.charCodeAt(0));
  for (const one of [charset, "utf-8"]) {
    try {
      return new TextDecoder(one, { fatal: true }).decode(bytes);
    } catch {
      // Unknown, or not what the file says it is.
    }
  }
  return new TextDecoder("windows-1252").decode(bytes);
}

function bytesAsText(file: Uint8Array) {
  const wide = file[0] === 0xff && file[1] === 0xfe ? "utf-16le" : "utf-16be";
  const isWide = wide === "utf-16le" || (file[0] === 0xfe && file[1] === 0xff);
  const bytes = isWide ? new TextEncoder().encode(new TextDecoder(wide).decode(file)) : file;
  let text = "";
  const from = bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf ? 3 : 0;
  for (let at = from; at < bytes.length; at += 32768) {
    text += String.fromCharCode(...bytes.subarray(at, at + 32768));
  }
  return text;
}
