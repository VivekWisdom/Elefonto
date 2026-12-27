import type { Metadata } from "next";
import { Suspense } from "react";
import { Fresh } from "@/components/fresh";
import { Screens } from "@/components/screens";
import { asCallLanguage } from "@/lib/call-languages";
import { asFull } from "@/lib/practice/instead";
import app from "../../../app.config.json";
import { TryScreen } from "./try-screen";

export const metadata: Metadata = {
  title: `Try a call · ${app.name}`,
  description: `Go through a made-up call with ${app.name}. Nobody is called, and it needs no account and no microphone.`,
  alternates: { canonical: "/try" },
};

/** For everyone, also when there is no space to be had, no microphone, or no answer from the API. */
export default function TryPage({ searchParams }: PageProps<"/try">) {
  return (
    <Screens>
      <Fresh>
        <Suspense>
          {searchParams.then((query) => (
            <TryScreen
              full={asFull(query.full)}
              first={typeof query.in === "string" ? asCallLanguage(query.in) : undefined}
            />
          ))}
        </Suspense>
      </Fresh>
    </Screens>
  );
}
