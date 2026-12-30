"use client";

import { useEffect, useRef } from "react";
import type { FamilyWords } from "@/lib/family/words";
import { danger, secondary } from "@/lib/ui";

type Props = {
  words: FamilyWords;
  /** It is about the reader, not somebody else. */
  me: boolean;
  name: string;
  open: boolean;
  /** Without a call there is nothing to go back to. */
  inCall: boolean;
  onOpen: (open: boolean) => void;
  /** They press 112. Whoever needs the help themselves leaves, so that nothing is in the way. */
  onCall: () => void;
};

/**
 * Somebody said something that sounds like an emergency. It covers everything until it is closed, and
 * then a line with the number stays above the page.
 */
export function Help({ words: t, me, name, open, inCall, onOpen, onCall }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (open && !dialog.current?.open) dialog.current?.showModal();
    if (!open) dialog.current?.close();
  }, [open]);

  const headline = me ? t.callNow112 : t.mayNeedHelp(name);
  const call = (
    <a href="tel:112" onClick={me ? onCall : undefined} className={danger}>
      {t.call112}
    </a>
  );
  return (
    <>
      <dialog
        ref={dialog}
        role="alertdialog"
        aria-labelledby="help-title"
        onClose={() => onOpen(false)}
        className="m-0 h-dvh max-h-none w-full max-w-none bg-background p-0 text-foreground"
      >
        <div className="mx-auto flex min-h-full w-full max-w-md flex-col justify-center gap-6 border-danger lg:max-w-3xl px-6 py-10">
          <h2 id="help-title" className="text-4xl leading-tight font-semibold text-balance text-danger">
            {headline}
          </h2>
          {!me && <p className="text-2xl">{t.helpThem(name)}</p>}
          {call}
          {inCall && (
            <button type="button" className={secondary} onClick={() => dialog.current?.close()}>
              {t.backToCall}
            </button>
          )}
        </div>
      </dialog>
      {!open && (
        <a
          href="tel:112"
          data-urgent
          className="sticky top-0 z-30 flex min-h-12 items-center justify-center gap-2 bg-danger px-4 py-2 text-center text-lg font-semibold text-white"
        >
          {me ? t.callNow112 : `${headline}. ${t.call112}`}
        </a>
      )}
    </>
  );
}
