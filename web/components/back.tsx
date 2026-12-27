import Link from "next/link";
import { back } from "@/lib/ui";
import { Chevron } from "./chevron";

/** The way back to another page, at the top of one or under a call that has ended. */
export function Back({ to, center, children }: { to: string; center?: boolean; children: string }) {
  return (
    <Link href={to} className={`${back} ${center ? "self-center" : "mb-2 self-start"}`}>
      <Chevron back />
      {children}
    </Link>
  );
}
