import { secondary } from "@/lib/ui";
import { t } from "./texts";

type Props = {
  question: string;
  /** What it changes, in a sentence or two. */
  children?: React.ReactNode;
  yes: string;
  busy: boolean;
  onYes: () => void;
  onNo: () => void;
};

/** The second step before anything that matters. The safe button is first, and has the keyboard. */
export function AskFirst({ question, children, yes, busy, onYes, onNo }: Props) {
  return (
    <div role="group" aria-label={question} className="flex flex-col gap-3 py-2">
      <p className="text-xl font-semibold wrap-anywhere">{question}</p>
      {children}
      <button type="button" autoFocus disabled={busy} onClick={onNo} className={secondary}>
        {t.keep}
      </button>
      <button type="button" disabled={busy} onClick={onYes} className={`${secondary} text-danger`}>
        {yes}
      </button>
    </div>
  );
}

/** What went wrong, or that it is done. */
export function Said({ done, failed }: { done?: string | null; failed?: string | null }) {
  return (
    <>
      <p role="status" className="text-lg font-semibold wrap-anywhere empty:hidden">
        {done}
      </p>
      {failed && (
        <p role="alert" className="text-lg text-danger">
          {failed}
        </p>
      )}
    </>
  );
}
