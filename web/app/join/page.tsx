import type { Metadata } from "next";
import app from "../../../app.config.json";
import { alone } from "@/components/alone";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import { JoinScreen } from "./join-screen";

export const metadata: Metadata = { title: app.name };

/** The user talks in the app with someone whom the AI rang at a set time. `/live` leads here. */
export default function JoinPage() {
  return (
    <Screens>
      <main className={`${alone} justify-between gap-8 px-6 py-8 text-center`}>
        <Fresh>
          <JoinScreen />
        </Fresh>
      </main>
    </Screens>
  );
}
