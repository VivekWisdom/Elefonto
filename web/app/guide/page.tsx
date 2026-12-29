import type { Metadata } from "next";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import app from "../../../app.config.json";
import { GuideScreen } from "./guide-screen";

export const metadata: Metadata = {
  title: "Guide",
  description: `How to do the main things in ${app.name}.`,
  alternates: { canonical: "/guide" },
};

/** For everyone: it needs no space, no microphone and no sign-in. */
export default function GuidePage() {
  return (
    <Screens>
      <Fresh>
        <GuideScreen />
      </Fresh>
    </Screens>
  );
}
