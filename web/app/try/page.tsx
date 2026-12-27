import type { Metadata } from "next";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import app from "../../../app.config.json";
import { TryScreen } from "./try-screen";

export const metadata: Metadata = {
  title: `Try a call · ${app.name}`,
  description: `Go through a made-up call with ${app.name}. Nobody is called, and it needs no account and no microphone.`,
  alternates: { canonical: "/try" },
};

/** For everyone, also when there is no space to be had, no microphone, or no answer from the API. */
export default function TryPage() {
  return (
    <Screens>
      <Fresh>
        <TryScreen />
      </Fresh>
    </Screens>
  );
}
