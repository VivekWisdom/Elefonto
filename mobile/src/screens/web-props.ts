import type { Account } from "../logic/web-app";

/** What the website's screens need from the app. */
export type WebProps = {
  account: Account;
  /** A call is on top. */
  hidden: boolean;
  returned: string | null;
  /** The code of an invitation between accounts that the app was opened with. */
  invite: string | null;
  /** The page behind a line on the phone that was pressed. */
  opens: string | null;
  onReturned: () => void;
  onOpened: () => void;
  onAccount: (account: Account) => void;
  onLeave: () => boolean;
};
