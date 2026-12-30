import type { Metadata } from "next";
import { Suspense } from "react";
import app from "../../../app.config.json";
import { alone } from "@/components/alone";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import { PhoneScreen } from "./phone-screen";

export const metadata: Metadata = { title: app.name };

/** The user presses Call, and the ordinary phone of this person rings. */
export default function PhonePage({ searchParams }: PageProps<"/phone">) {
  return (
    <Screens>
      <main className={`${alone} justify-between gap-8 px-6 py-8 text-center`}>
        <Suspense>
          {searchParams.then(({ person }) => (
            <Fresh>
              <PhoneScreen personId={typeof person === "string" ? person : ""} />
            </Fresh>
          ))}
        </Suspense>
      </main>
    </Screens>
  );
}
