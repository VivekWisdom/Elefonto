import type { Metadata } from "next";
import app from "../../../app.config.json";
import { FamilyScreen } from "./family-screen";

export const metadata: Metadata = {
  title: app.name,
  robots: { index: false },
  referrer: "no-referrer",
};

/** For whoever opens the link of a family call, and for the one who made it. No account is needed. */
export default function FamilyPage() {
  return <FamilyScreen />;
}
