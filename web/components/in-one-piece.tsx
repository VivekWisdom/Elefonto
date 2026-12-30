/** The sentence, with its number on one line, however narrow the screen. */
export function InOnePiece({ text, number }: { text: string; number: string }) {
  const at = text.indexOf(number);
  return (
    <>
      {text.slice(0, at)}
      <span className="whitespace-nowrap">{number}</span>
      {text.slice(at + number.length)}
    </>
  );
}
