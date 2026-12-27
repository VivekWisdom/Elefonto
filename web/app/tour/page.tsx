import type { Metadata } from "next";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import app from "../../../app.config.json";
import { TourScreen } from "./tour-screen";

export const metadata: Metadata = {
  title: "Tour",
  description: `A look around ${app.name}, with made-up people.`,
  alternates: { canonical: "/tour" },
};

/** For everyone: it needs no space, no microphone and no sign-in. */
export default function TourPage() {
  return (
    <Screens>
      <Fresh>
        <TourScreen />
      </Fresh>
    </Screens>
  );
}
