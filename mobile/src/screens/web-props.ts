import type { Account } from "../logic/web-app";

/** What the website's screens need from the app. */
export type WebProps = {
  account: Account;
  /** A call is on top. */
  hidden: boolean;
  returned: string | null;
  /** The code of an invitation between accounts that the app was opened with. */
  invite: string | null;
  onReturned: () => void;
  onAccount: (account: Account) => void;
  onLeave: () => boolean;
};
