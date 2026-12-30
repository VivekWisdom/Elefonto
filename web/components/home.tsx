import Link from "next/link";
import { Wordmark } from "./logo/wordmark";

/** The logo at the top of a page to read, which leads to the front page. */
export function Home() {
  return (
    <Link
      href="/"
      className="self-start rounded-lg focus-visible:outline-4 focus-visible:outline-offset-4 focus-visible:outline-foreground"
    >
      <Wordmark className="h-12" />
    </Link>
  );
}
