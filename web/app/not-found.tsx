import Link from "next/link";
import app from "../../app.config.json";
import { alone, Named, Side } from "@/components/alone";
import { primary, title } from "@/lib/ui";

/** For an address that leads nowhere. In English, because it has no screen language. */
export default function NotFound() {
  return (
    <main className={`${alone} justify-between gap-8 px-6 py-8`}>
      <Named />
      <div className="flex flex-1 flex-col justify-center gap-4">
        <h1 className={title}>This page isn’t here</h1>
        <p className="text-xl text-muted">The address may be wrong or incomplete.</p>
      </div>
      <Side>
        <Link href="/" className={primary}>
          Go to {app.name}
        </Link>
      </Side>
    </main>
  );
}
