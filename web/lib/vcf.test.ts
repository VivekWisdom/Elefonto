import assert from "node:assert/strict";
import { test } from "node:test";
import { LARGEST_FILE, MOST_PEOPLE, peopleIn, readContactFile } from "./vcf.ts";

const bytes = (text: string) => new TextEncoder().encode(text);
const card = (lines: string[], version = "3.0") =>
  ["BEGIN:VCARD", `VERSION:${version}`, ...lines, "END:VCARD", ""].join("\r\n");
const read = (lines: string[], version?: string) => peopleIn(bytes(card(lines, version)));

test("a card from an iPhone", () => {
  const found = read([
    "PRODID:-//Apple Inc.//iPhone OS 19.0//EN",
    "N:Rao;Didi;;;",
    "FN:Didi Rao",
    "item1.TEL;type=pref:00000 00001",
    "item1.X-ABLabel:_$!<Other>!$_",
    "TEL;type=CELL;type=VOICE:+00 00000 00002",
    "PHOTO;ENCODING=b;TYPE=JPEG:AAAA",
    " BBBB",
  ]);
  assert.deepEqual(found, [{ name: "Didi Rao", phone: "+00 00000 00002" }]);
});

test("several numbers: the mobile one, or else the first", () => {
  const home = ["FN:Didi", "TEL;TYPE=HOME:1", "TEL;TYPE=WORK:2"];
  assert.equal(read(home)[0].phone, "1");
  assert.equal(read([...home, 'TEL;VALUE=uri;TYPE="voice,cell":tel:+3;ext=4'], "4.0")[0].phone, "+3");
  assert.equal(read(["FN:Didi"])[0].phone, "");
});

test("without a full name, its parts are used", () => {
  assert.equal(read(["N:Rao;Didi;K;Dr;", "TEL:1"])[0].name, "Didi K Rao");
  assert.equal(read(["FN:", "N:;Didi;;;"])[0].name, "Didi");
  assert.deepEqual(read(["TEL:1"]), []);
  assert.deepEqual(read(["N:;;;;", "ORG:Shop"]), []);
});

test("long lines are put together, also in the middle of a letter", () => {
  assert.equal(read(["FN:Didi", "  Rao"])[0].name, "Didi Rao");
  const whole = bytes(card(["FN:दीदी"]));
  const at = whole.indexOf(0xe0) + 1;
  const cut = new Uint8Array([...whole.slice(0, at), 13, 10, 32, ...whole.slice(at)]);
  assert.equal(peopleIn(cut)[0].name, "दीदी");
});

test("the old kind, with quoted letters, soft line ends and a character set", () => {
  const quoted = [
    "N;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:;=E0=A4=A6=E0=A5=80=E0=A4=A6=",
    "=E0=A5=80;;;",
    "TEL;CELL:1",
  ];
  assert.deepEqual(read(quoted, "2.1"), [{ name: "दीदी", phone: "1" }]);
  assert.equal(read(["FN;QUOTED-PRINTABLE;CHARSET=ISO-8859-1:Ren=E9e"], "2.1")[0].name, "Renée");
  assert.equal(read(["FN:Didi", " Rao"], "2.1")[0].name, "Didi Rao");
  // Not what it says it is.
  assert.equal(read(["FN;QUOTED-PRINTABLE;CHARSET=NOPE:Ren=C3=A9e"], "2.1")[0].name, "Renée");
});

test("escaped signs, small letters and strange line ends", () => {
  assert.equal(read(["FN:Didi\\, the\\; elder\\nRao\\\\"])[0].name, "Didi, the; elder Rao\\");
  assert.equal(read(["N:Rao\\;Das;Didi;;;"])[0].name, "Didi Rao;Das");
  assert.equal(read(["N:Rao\\\\;Didi;;;"])[0].name, "Didi Rao\\"); // the "\\" is escaped, not the ";"
  assert.equal(read(["N:Rao;Didi\\"])[0].name, "Didi\\ Rao");
  const small = "begin:vcard\nversion:3.0\nfn:Didi\ntel:1\nend:vcard";
  assert.deepEqual(peopleIn(bytes(small)), [{ name: "Didi", phone: "1" }]);
  assert.equal(peopleIn(bytes(small.replaceAll("\n", "\r"))).length, 1);
});

test("other ways to save the file", () => {
  assert.equal(peopleIn(bytes(`\ufeff${card(["FN:दीदी"])}`))[0].name, "दीदी");
  const text = `\ufeff${card(["FN:दीदी"])}`;
  const wide = new Uint8Array(new Uint16Array([...text].map((one) => one.charCodeAt(0))).buffer);
  assert.equal(peopleIn(wide)[0].name, "दीदी");
});

test("a list of people is not a person", () => {
  assert.deepEqual(read(["KIND:group", "FN:Family"], "4.0"), []);
  assert.deepEqual(read(["FN:Family", "X-ADDRESSBOOKSERVER-KIND:group"]), []);
});

test("a broken file gives nothing, and one broken card doesn't spoil the rest", async () => {
  for (const wrong of ["", "hello", "BEGIN:VCARD", "BEGIN:VCARD\nFN:Didi", "\0\0\0", "END:VCARD\nBEGIN:VCARD"]) {
    assert.deepEqual(await readContactFile(new Blob([wrong])), []);
  }
  const noise = new Uint8Array(5000).map((_, at) => (at * 7919) % 256);
  assert.deepEqual(await readContactFile(new Blob([noise])), []);
  const mixed = card(["FN;ENCODING=QUOTED-PRINTABLE:=ZZ=", "TEL"]) + card(["FN:Didi"]);
  assert.equal(peopleIn(bytes(mixed)).at(-1)?.name, "Didi");
  const unreadable = { size: 1, arrayBuffer: () => Promise.reject(new Error("gone")) } as Blob;
  assert.deepEqual(await readContactFile(unreadable), []);
});

test("very large files stop at a limit, and quickly", async () => {
  const many = card(["FN:Didi", "TEL:1"]).repeat(MOST_PEOPLE + 10);
  assert.equal(peopleIn(bytes(many)).length, MOST_PEOPLE);
  assert.deepEqual(await readContactFile(new Blob([new Uint8Array(LARGEST_FILE + 1)])), []);
});

test("no file of the largest size takes long, however it is made", () => {
  const size = LARGEST_FILE - 200;
  const times = (text: string) => text.repeat(size / text.length);
  const soft = "FN;ENCODING=QUOTED-PRINTABLE:a=";
  for (const [kind, file] of Object.entries({
    beginnings: times("BEGIN:VCARD\r\n"),
    picture: card(["FN:Didi", `PHOTO:${times("A")}`]),
    quotes: card([`TEL;${times('";')}`]),
    settings: card([`TEL${times(";a")}`]),
    "soft line ends": card([soft, times("b=\r\n")], "2.1"),
    "empty soft line ends": card([soft, times("=\n")], "2.1"),
    "folded lines": card(["FN:a", times(" b\r\n")]),
    parts: card([`N:${times(";")}`]),
    "short parts": card([`N:${times("a;")}`]),
    "parts of a full name": card([`FN:${times("a;")}`]),
    escapes: card([`N:${times("\\")}`]),
    spaces: card([`FN:a${times(" ")}b`]),
    names: card([times("FN:a\r\n")]),
  })) {
    const started = performance.now();
    peopleIn(bytes(file));
    const took = performance.now() - started;
    // Under a second on a laptop. GitHub's machines take a few times longer.
    assert.ok(took < 4000, `${kind}: ${Math.round(took)} ms`);
  }
});
